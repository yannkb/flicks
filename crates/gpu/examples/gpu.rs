//! Draws the pictures of `blood/compare/colors.py`, for comparison with `blood/compare`: `gpu FILE OUT` writes all pixels
//! and prints the errors, `gpu time FILE` says how long each picture takes.
use flicks_gpu::*;

fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    let d = std::fs::read(&a[if a[0] == "time" { 1 } else { 0 }]).unwrap();
    let instance = wgpu::Instance::new(wgpu::InstanceDescriptor::new_without_display_handle());
    let adapter = pollster::block_on(instance.request_adapter(&Default::default())).unwrap();
    let wanted = wgpu::DeviceDescriptor {
        required_features: P010_FEATURES,
        required_limits: adapter.limits(),
        ..Default::default()
    };
    let (device, queue) = pollster::block_on(adapter.request_device(&wanted)).unwrap();
    let mut renderer = Renderer::new(&device);
    let (mut at, mut out) = (0, Vec::new());
    while at < d.len() {
        let n: Vec<u32> = d[at..at + 60].as_chunks::<4>().0.iter().map(|b| u32::from_le_bytes(*b)).collect();
        let peak = f32::from_bits(n[14]);
        let [y, uv] = [n[8] as usize, n[9] as usize];
        let planes = [&d[at + 60..at + 60 + y], &d[at + 60 + y..at + 60 + y + uv]];
        at += 60 + y + uv;
        let how = n[13];
        let frame = CpuFrame {
            size: [n[0], n[1]],
            crop: [n[2], n[3], n[4], n[5]],
            format: if how & 1 == 0 { PixelFormat::Nv12 } else { PixelFormat::P010 },
            planes,
            strides: [n[6], n[7]],
            color: Color {
                matrix: [Matrix::Bt601, Matrix::Bt709, Matrix::Bt2020][(how >> 1 & 3) as usize],
                range: if how >> 3 & 1 == 0 { Range::Limited } else { Range::Full },
                transfer: [Transfer::Bt1886, Transfer::Srgb, Transfer::Pq, Transfer::Hlg][(how >> 4 & 3) as usize],
                primaries: if how >> 6 & 1 == 0 { Primaries::Bt709 } else { Primaries::Bt2020 },
                peak_nits: peak,
            },
        };
        let size = [n[10], n[11]];
        let mut draw = |frame: &CpuFrame<'_>| -> Result<Vec<u8>, Error> {
            let frame = renderer.upload(&queue, frame)?;
            let format = wgpu::TextureFormat::Bgra8UnormSrgb;
            let rect = [0.0, 0.0, size[0] as f32, size[1] as f32];
            let draw = renderer.prepare(&frame, Target { format, size, rect, srgb_blend: false })?;
            let whole = wgpu::Extent3d { width: size[0], height: size[1], depth_or_array_layers: 1 };
            let texture = device.create_texture(&wgpu::TextureDescriptor {
                label: None,
                size: whole,
                mip_level_count: 1,
                sample_count: 1,
                dimension: wgpu::TextureDimension::D2,
                format,
                usage: wgpu::TextureUsages::RENDER_ATTACHMENT | wgpu::TextureUsages::COPY_SRC,
                view_formats: &[],
            });
            let view = texture.create_view(&Default::default());
            let once = || {
                let mut encoder = device.create_command_encoder(&Default::default());
                let mut pass = encoder.begin_render_pass(&wgpu::RenderPassDescriptor {
                    color_attachments: &[Some(wgpu::RenderPassColorAttachment {
                        view: &view,
                        depth_slice: None,
                        resolve_target: None,
                        ops: wgpu::Operations {
                            load: wgpu::LoadOp::Clear(wgpu::Color::BLACK),
                            store: wgpu::StoreOp::Store,
                        },
                    })],
                    ..Default::default()
                });
                draw.record(&mut pass);
                drop(pass);
                queue.submit([encoder.finish()]);
                device.poll(wgpu::PollType::wait_indefinitely()).unwrap();
            };
            once();
            if a[0] == "time" {
                let t = std::time::Instant::now();
                (0..200).for_each(|_| once());
                eprintln!("{} us", t.elapsed().as_micros() / 200);
                return Ok(Vec::new());
            }
            let stride = (size[0] * 4).div_ceil(256) * 256;
            let back = device.create_buffer(&wgpu::BufferDescriptor {
                label: None,
                size: u64::from(stride) * u64::from(size[1]),
                usage: wgpu::BufferUsages::MAP_READ | wgpu::BufferUsages::COPY_DST,
                mapped_at_creation: false,
            });
            let mut encoder = device.create_command_encoder(&Default::default());
            let layout = wgpu::TexelCopyBufferLayout { offset: 0, bytes_per_row: Some(stride), rows_per_image: None };
            encoder.copy_texture_to_buffer(
                texture.as_image_copy(),
                wgpu::TexelCopyBufferInfo { buffer: &back, layout },
                whole,
            );
            queue.submit([encoder.finish()]);
            back.slice(..).map_async(wgpu::MapMode::Read, |r| r.unwrap());
            device.poll(wgpu::PollType::wait_indefinitely()).unwrap();
            let bytes = back.slice(..).get_mapped_range().unwrap().to_vec();
            Ok(bytes.chunks(stride as usize).flat_map(|r| &r[..size[0] as usize * 4]).copied().collect())
        };
        match draw(&frame) {
            Ok(p) => out.extend(p),
            Err(e) => eprintln!("{e}"),
        }
    }
    if a[0] != "time" {
        std::fs::write(&a[1], out).unwrap();
    }
}
