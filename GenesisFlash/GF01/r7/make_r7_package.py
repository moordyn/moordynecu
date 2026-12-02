"""Build the private GF01_R7_Bench package from build-r7/gf01_r7.elf. No USB access.
Packets come from the existing HW46 packet producer (GF01_R4_Bench/validate.py),
cross-checked by regenerating the installed R6 and rollback packet streams."""
import hashlib, importlib.util, json, shutil, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent
PUB = ROOT.parent
OUT = PUB / "GF01_R7_Bench"
R4 = PUB / "GF01_R4_Bench"
sys.path.insert(0, str(ROOT))
from release_preflight import build_image
from update_protocol import validate_inputs
def sha(b): return hashlib.sha256(b).hexdigest()

def main():
    assert not OUT.exists(), f"{OUT} exists; never overwrite a package"
    elf = (ROOT / "build-r7/gf01_r7.elf").read_bytes()
    image, end, sram = build_image(elf)
    spec = importlib.util.spec_from_file_location("hw46_model", R4 / "validate.py")
    model = importlib.util.module_from_spec(spec); spec.loader.exec_module(model)
    reference = (R4 / "reference/Flash1.96_HW_0x46.bin").read_bytes()
    eeprom = (R4 / "backups/eeprom_1.bin").read_bytes()
    r6 = PUB / "GF01_R6_Bench"
    assert b"".join(model.packetize(reference, (r6 / "gf01_r6.application.bin").read_bytes())) == (r6 / "gf01_r6.packets").read_bytes(), "producer does not reproduce installed R6 packets"
    for name in ("hxc7", "hxca", "hxcb"):
        assert b"".join(model.packetize(reference, (R4 / "rollback" / f"{name}.application.bin").read_bytes())) == (R4 / "rollback" / f"{name}.packets").read_bytes()
    stream = b"".join(model.packetize(reference, image))
    packets = validate_inputs(image, stream, sha(image))
    actual, n, header, inhibit = model.model(reference, eeprom, packets)
    assert n == 120 and header and not inhibit and actual[:0x3c00] == image and actual[0x3c00:] == reference[0x3c00:]
    OUT.mkdir()
    (OUT / "gf01_r7.application.bin").write_bytes(image)
    (OUT / "gf01_r7.packets").write_bytes(stream)
    for f in ("gf01_r7.py", "genesis_r7.py", "fake_r7.py", "install_r7.py"):
        shutil.copy2(ROOT / f, OUT / f)
    for f in ("host_codec.py", "qualification.py", "update_protocol.py", "verify_original_backup.py"):
        shutil.copy2(r6 / f, OUT / f)
    manifest = {"status": "BENCH_CANDIDATE_UNQUALIFIED", "hardware": "HW46", "protocol": 7,
                "source_sha256": sha((r6 / "gf01_r6.application.bin").read_bytes()),
                "application_sha256": sha(image), "packets_sha256": sha(stream), "elf_sha256": sha(elf),
                "application_bytes": len(image), "packet_count": len(packets), "flash_used": end,
                "static_sram": sram, "physical_validation": False,
                "files": {p.name: sha(p.read_bytes()) for p in sorted(OUT.iterdir()) if p.is_file()}}
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    shutil.make_archive(str(OUT), "zip", PUB, OUT.name)
    print(json.dumps(manifest, indent=2))
    print("PASS: package", OUT, "and", str(OUT) + ".zip")

if __name__ == "__main__":
    main()
