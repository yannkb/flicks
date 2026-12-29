#!/usr/bin/env python3
"""Holds both clients against servers with certificates of all kinds: `certificates.py DIR RUST BLOOD`, with the two
halves of `compare.client`. Needs OpenSSL 3 or later. Prints which ones each takes."""
import os, subprocess, sys, time

DIR, RUST, BLOOD = sys.argv[1:4]
os.makedirs(DIR, exist_ok=True)
os.chdir(DIR)


def run(*a):
    p = subprocess.run(["openssl", *a], capture_output=True, text=True)
    if p.returncode:
        raise SystemExit(f"{a}: {p.stderr}")


def key(name, kind):
    if kind.startswith("rsa"):
        run("genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:" + kind[3:], "-out", name + ".key")
    elif kind == "ed25519":
        run("genpkey", "-algorithm", "ED25519", "-out", name + ".key")
    else:
        run("genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:" + kind, "-out", name + ".key")


ROOT = "basicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign,cRLSign\n"
LEAF = "subjectAltName=DNS:localhost\n"


def cert(name, by, ext, kind="P-256", subject=None, start=-1, end=30, sign=("-sha256",)):
    key(name, kind)
    day = lambda n: time.strftime("%Y%m%d%H%M%SZ", time.gmtime(time.time() + n * 86400))
    open(name + ".ext", "w").write(ext)
    run("req", "-new", "-key", name + ".key", "-subj", "/CN=" + (subject or name), "-out", name + ".csr", *(() if kind == "ed25519" else ("-sha256",)))
    signer = ["-signkey", name + ".key"] if by is None else ["-CA", by + ".pem", "-CAkey", by + ".key"]
    extra = ["-extfile", name + ".ext"] if ext else []
    run("x509", "-req", "-in", name + ".csr", *signer, *extra, "-not_before", day(start), "-not_after", day(end), *sign, "-out", name + ".pem")


CASES = []  # name, chain, authority


def case(name, by="root", ext=LEAF, chain=(), authority="root", **more):
    more.setdefault("subject", "leaf")
    cert(name, by, ext, **more)
    CASES.append((name, [name, *chain], authority))


def middle(name, by="root", ext=ROOT, **more):
    cert(name, by, ext, **more)


def make():
    cert("root", None, ROOT)
    case("good")
    case("rsa2048", kind="rsa2048")
    case("rsa4096", kind="rsa4096")
    case("rsa1024", kind="rsa1024")
    case("p384", kind="P-384")
    case("p521", kind="P-521")
    case("secp256k1", kind="secp256k1")
    case("ed25519", kind="ed25519")
    case("signed-sha384", sign=("-sha384",))
    case("signed-sha512", sign=("-sha512",))
    case("signed-sha1", sign=("-sha1",))
    case("signed-sha224", sign=("-sha224",))
    case("signed-sha3", sign=("-sha3-256",))
    case("no-names", ext="", subject="localhost")
    case("other-name", ext="subjectAltName=DNS:other\n", subject="localhost")
    case("capitals", ext="subjectAltName=DNS:LocalHost\n")
    case("dot", ext="subjectAltName=DNS:localhost.\n")
    case("star", ext="subjectAltName=DNS:*\n")
    case("star-part", ext="subjectAltName=DNS:local*\n")
    case("second-name", ext="subjectAltName=DNS:a,DNS:localhost\n")
    case("ip", ext="subjectAltName=IP:127.0.0.1\n", subject="localhost")
    case("mail", ext="subjectAltName=email:localhost@localhost\n", subject="localhost")
    case("expired", start=-9, end=-1)
    case("early", start=1)
    case("for-clients", ext=LEAF + "extendedKeyUsage=clientAuth\n")
    case("for-servers", ext=LEAF + "extendedKeyUsage=serverAuth,clientAuth\n")
    case("for-anything", ext=LEAF + "extendedKeyUsage=anyExtendedKeyUsage\n")
    case("for-servers-critical", ext=LEAF + "extendedKeyUsage=critical,serverAuth\n")
    case("unknown", ext=LEAF + "1.2.3.4=ASN1:UTF8String:x\n")
    case("unknown-critical", ext=LEAF + "1.2.3.4=critical,ASN1:UTF8String:x\n")
    case("usage-sign", ext=LEAF + "keyUsage=critical,digitalSignature\n")
    case("usage-encipher", ext=LEAF + "keyUsage=critical,keyEncipherment\n")
    case("authority", ext=LEAF + "basicConstraints=critical,CA:TRUE\n")
    case("not-authority", ext=LEAF + "basicConstraints=critical,CA:FALSE\n")
    case("policies", ext=LEAF + "certificatePolicies=critical,1.2.3\n")
    middle("mid")
    case("through", by="mid", chain=["mid"])
    case("through-missing", by="mid")
    case("through-extra", by="mid", chain=["good", "mid", "root"])
    middle("mid2", by="mid")
    case("two-in-order", by="mid2", chain=["mid2", "mid"])
    case("two-out-of-order", by="mid2", chain=["mid", "mid2"])
    middle("mid-old", start=-9, end=-1)
    case("through-old", by="mid-old", chain=["mid-old"])
    middle("mid-none", ext="basicConstraints=CA:FALSE\n")
    case("through-no-authority", by="mid-none", chain=["mid-none"])
    middle("mid-bare", ext="")
    case("through-bare", by="mid-bare", chain=["mid-bare"])
    middle("mid-usage", ext="basicConstraints=critical,CA:TRUE\nkeyUsage=critical,digitalSignature\n")
    case("through-wrong-usage", by="mid-usage", chain=["mid-usage"])
    middle("mid-clients", ext=ROOT + "extendedKeyUsage=clientAuth\n")
    case("through-for-clients", by="mid-clients", chain=["mid-clients"])
    middle("mid-short", ext="basicConstraints=critical,CA:TRUE,pathlen:0\nkeyUsage=critical,keyCertSign\n")
    case("path-fits", by="mid-short", chain=["mid-short"])
    middle("mid-long", by="mid-short")
    case("path-too-long", by="mid-long", chain=["mid-long", "mid-short"])
    for name, rule in [("permits", "permitted;DNS:localhost"), ("permits-other", "permitted;DNS:other"), ("excludes", "excluded;DNS:localhost"), ("excludes-other", "excluded;DNS:other"),
                       ("permits-ip", "permitted;IP:10.0.0.0/255.0.0.0")]:
        middle("mid-" + name, ext=ROOT + "nameConstraints=critical," + rule + "\n")
        case("through-" + name, by="mid-" + name, chain=["mid-" + name])
    middle("mid-rsa1024", kind="rsa1024")
    case("through-rsa1024", by="mid-rsa1024", chain=["mid-rsa1024"])
    middle("mid-rsa2048", kind="rsa2048")
    case("through-rsa2048", by="mid-rsa2048", chain=["mid-rsa2048"])
    case("through-pss", by="mid-rsa2048", chain=["mid-rsa2048"], sign=("-sha256", "-sigopt", "rsa_padding_mode:pss", "-sigopt", "rsa_pss_saltlen:digest"))
    middle("mid-p384", kind="P-384")
    case("through-p384", by="mid-p384", chain=["mid-p384"], sign=("-sha384",))
    case("through-p384-sha256", by="mid-p384", chain=["mid-p384"])
    middle("mid-p521", kind="P-521")
    case("through-p521", by="mid-p521", chain=["mid-p521"], sign=("-sha512",))
    middle("mid-k1", kind="secp256k1")
    case("through-secp256k1", by="mid-k1", chain=["mid-k1"])
    middle("mid-ed", kind="ed25519")
    case("through-ed25519", by="mid-ed", chain=["mid-ed"], sign=())
    middle("mid-sha1", sign=("-sha1",))
    case("through-sha1", by="mid-sha1", chain=["mid-sha1"])
    last = "root"
    names = []
    for i in range(9):
        middle(f"deep{i}", by=last)
        last = f"deep{i}"
        names.insert(0, last)
        if i in (2, 4, 5, 6, 7, 8):
            case(f"depth{i + 1}", by=last, chain=names)
    cert("weak-root", None, ROOT, kind="rsa1024", sign=("-sha1",))
    case("weak-authority", by="weak-root", authority="weak-root")
    cert("sha1-root", None, ROOT, sign=("-sha1",))
    case("sha1-authority", by="sha1-root", authority="sha1-root")
    cert("old-root", None, ROOT, start=-9, end=-1)
    case("old-authority", by="old-root", authority="old-root")
    cert("bare-root", None, "")
    case("bare-authority", by="bare-root", authority="bare-root")
    cert("named-root", None, ROOT + "nameConstraints=critical,permitted;DNS:other\n")
    case("constrained-authority", by="named-root", authority="named-root")
    case("trusts-middle", by="mid", authority="mid")
    cert("self", None, LEAF)
    CASES.append(("trusts-itself", ["self"], "self"))
    CASES.append(("trusts-the-leaf", ["good"], "good"))
    CASES.append(("trusts-none", ["good"], "bare-root"))


def main():
    make()
    servers, args = [], []
    for i, (name, chain, authority) in enumerate(CASES):
        open(f"{name}.chain", "w").write("".join(open(c + ".pem").read() for c in chain[1:]))
        run("x509", "-in", authority + ".pem", "-outform", "DER", "-out", authority + ".der")
        port = 20000 + i
        more = ["-cert_chain", f"{name}.chain"] if len(chain) > 1 else []
        servers.append(subprocess.Popen(["openssl", "s_server", "-accept", str(port), "-cert", chain[0] + ".pem", "-key", chain[0] + ".key", *more, "-www", "-quiet", "-tls1_3", "-cipher", "ALL:@SECLEVEL=0"],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        args += [f"localhost:{port}", authority + ".der"]
    time.sleep(3)
    try:
        out = [subprocess.run([b, "certificates", *args], capture_output=True, text=True).stdout.splitlines() for b in (RUST, BLOOD)]
    finally:
        for s in servers:
            s.kill()
    print(len(CASES), "certificates,", sum(a.split(" ")[0] == "taken" for a in out[0]), "taken by Rust")
    assert len(out[0]) == len(out[1]) == len(CASES)
    for (name, _, _), a, b in zip(CASES, *out):
        same = a.split(" ")[0] == b.split(" ")[0]
        print("  " if same else "!!", name, "|", a, "|", b)


main()
