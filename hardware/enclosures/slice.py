"""Slice the PangoMesh enclosure parts for the Bambu X1 Carbon (0.4 nozzle, PETG) into a .gcode.3mf.
(The TPU gaskets of the older designs in previous/ were printed on a separate printer.)

Flattens Bambu Studio's system presets (resolving "inherits"), applies the overrides
below and runs the Bambu Studio CLI. Run with plain python3:
    python3 slice.py simple
The Bambu Studio paths default to the macOS install; set BAMBU_STUDIO_APP and BAMBU_STUDIO_PROFILES
to use another install (Linux AppImage, Windows).
"""
import json, os, subprocess, sys

APP = os.environ.get("BAMBU_STUDIO_APP", "/Applications/BambuStudio.app/Contents/MacOS/BambuStudio")
PROF = os.environ.get("BAMBU_STUDIO_PROFILES", "/Applications/BambuStudio.app/Contents/Resources/profiles/BBL")
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")

MACHINE = "Bambu Lab X1 Carbon 0.4 nozzle"
PROCESS = "0.20mm Standard @BBL X1C"
FILAMENT = "Generic PETG"
PROCESS_OVERRIDES = {
    "wall_loops": "4",
    "top_shell_layers": "5",
    "bottom_shell_layers": "4",
    "sparse_infill_density": "25%",
    "sparse_infill_pattern": "gyroid",
    "enable_support": "0",
    "brim_type": "no_brim",
}
PLATE = "Textured PEI Plate"
# python3 slice.py [simple|relay|gateway]: one .gcode.3mf per entry (the gateway tub and lid do not fit one X1C plate)
JOBS = {
    # simple boxes v1 (simple_boxes.py): tub + lid per box, printed solid for watertight walls
    "simple": [(("simple_relay_tub.stl", "simple_relay_lid.stl"), "simple_relay_X1C_PETG.gcode.3mf"),
               (("simple_gateway_tub.stl",), "simple_gateway_1_tub_X1C_PETG.gcode.3mf"),
               (("simple_gateway_lid.stl",), "simple_gateway_2_lid_X1C_PETG.gcode.3mf")],
    # relay v0.7 (3 x 2xAA holders, 2S3P); the TPU gasket and SMA boot print on the Prusa
    "relay": [(("relay_tub.stl", "relay_lid.stl", "relay_saddle.stl", "relay_tray.stl"),
               "relay_box_X1C_PETG.gcode.3mf")],
    # gateway v0.6 (the slicer opens extra plates when parts do not fit one X1C plate)
    "gateway": [(("gateway_tub.stl",), "gateway_1_tub_X1C_PETG.gcode.3mf"),
                (("gateway_lid.stl", "gateway_tray.stl", "gateway_pi_clamp_top.stl", "gateway_pi_clamp_bottom.stl", "gateway_r9704_frame.stl"),
                 "gateway_2_lid_tray_X1C_PETG.gcode.3mf"),
                (("gateway_saddle.stl", "gateway_batt_saddle.stl"), "gateway_3_saddles_X1C_PETG.gcode.3mf"),
                (("gateway_batt_tub.stl", "gateway_batt_lid.stl"), "gateway_4_battery_box_X1C_PETG.gcode.3mf")],
}
JOB_OVERRIDES = {"simple": {"sparse_infill_density": "100%", "sparse_infill_pattern": "zig-zag"}}
FILAMENT_OVERRIDES = {"filament_colour": ["#F7953F"]}  # orange PETG in AMS slot A2


def load(kind, name):
    d = json.load(open(os.path.join(PROF, kind, name + ".json")))
    parent = d.get("inherits")
    if parent:
        base = load(kind, parent)
        base.update(d)
        d = base
    d.pop("inherits", None)
    # machine presets pull their real G-code (start/end/filament change/...) from templates
    for inc in d.pop("include", []):
        t = json.load(open(os.path.join(PROF, kind, inc + ".json")))
        d.update({k: v for k, v in t.items() if k not in ("name", "instantiation", "type", "from")})
    return d


def flat(kind, name, overrides=None):
    d = load(kind, name)
    d.update(overrides or {})
    d["name"] = name
    d["from"] = "system"
    p = os.path.join(OUT, f"_{kind}.json")
    json.dump(d, open(p, "w"), indent=1)
    return p


def main():
    os.makedirs(OUT, exist_ok=True)
    m = flat("machine", MACHINE)
    job = sys.argv[1] if len(sys.argv) > 1 else "relay"
    p = flat("process", PROCESS, dict(PROCESS_OVERRIDES, **JOB_OVERRIDES.get(job, {})))
    f = flat("filament", FILAMENT, FILAMENT_OVERRIDES)
    rc = 0
    for names, out_3mf in JOBS[job]:
        rc = rc or slice_one(m, p, f, names, out_3mf)
    sys.exit(rc)


def slice_one(m, p, f, names, out_3mf):
    stls = [os.path.join(OUT, s) for s in names]
    cmd = [APP, "--debug", "2", "--arrange", "1", "--orient", "0",
           "--curr-bed-type", PLATE,
           "--load-settings", f"{m};{p}", "--load-filaments", f,
           "--slice", "0", "--min-save",
           "--export-3mf", out_3mf,
           "--outputdir", OUT] + stls
    print(" ".join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True)
    print(r.stdout[-3000:]); print(r.stderr[-3000:], file=sys.stderr)
    if r.returncode == 0:
        set_model_id(os.path.join(OUT, out_3mf))
    return r.returncode


def set_model_id(path, model_id="BL-P001"):
    """The CLI leaves printer_model_id empty; Bambu Connect/the printer expect the X1C id."""
    import zipfile, shutil
    tmp = path + ".tmp"
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "Metadata/slice_info.config":
                data = data.replace(b'key="printer_model_id" value=""',
                                    ('key="printer_model_id" value="%s"' % model_id).encode())
            zout.writestr(item, data)
    shutil.move(tmp, path)


if __name__ == "__main__":
    main()
