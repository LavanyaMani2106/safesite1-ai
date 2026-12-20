"""
Camera driver and camera name patch for SafeSite.AI (run after patch_camera_select.py).

  - Camera Setup gets a "Camera driver" choice. Iriun Webcam is a DirectShow virtual camera that the
    automatic driver can miss; choose DirectShow and scan again to see it.
  - You can set the name shown on Live Monitoring (it said "Laptop Webcam" no matter which camera was used).
  - The driver and name are remembered in camera_settings.json.

Run it from anywhere (restart the backend afterwards):
    py patch_camera_driver.py

The folders default to your usual ones. To override: set SAFESITE_BACKEND / SAFESITE_FRONTEND.
Backups: app.py.before_cameradriver.bak and the step_cameradriver_backup folder (frontend).
If anything does not match, nothing is changed.
"""
import json
import os
import shutil
import sys

BACKEND_DIR = os.environ.get("SAFESITE_BACKEND", r"C:\Users\Lenovo\safesite-ai")
FRONTEND_DIR = os.environ.get("SAFESITE_FRONTEND", r"C:\Users\Lenovo\Construction_Safety-\frontend")
SRC = os.path.join(FRONTEND_DIR, "src")
APP_PATH = os.path.join(BACKEND_DIR, "app.py")
FRONT_PATHS = {
    "api": os.path.join(SRC, "services", "api.ts"),
}
PAGE_PATH = os.path.join(SRC, "pages", "CameraSetup", "CameraSetup.tsx")
BACKUP_FRONT = os.path.join(FRONTEND_DIR, "step_cameradriver_backup")

DATA = json.loads(r'''{"backend_edits": [["backend: remember the opened driver", "    cap = None\n    opened_index = camera_settings[\"index\"]\n", "    cap = None\n    opened_index = camera_settings[\"index\"]\n    opened_driver = camera_settings[\"driver\"]\n"], ["backend: open with the chosen driver", "            opened_index = camera_settings[\"index\"]\n            cap = cv2.VideoCapture(opened_index)", "            opened_index = camera_settings[\"index\"]\n            opened_driver = camera_settings[\"driver\"]\n            cap = _open_camera(opened_index, opened_driver)"], ["backend: switch when the driver changes too", "        if camera_settings[\"index\"] != opened_index:", "        if camera_settings[\"index\"] != opened_index or camera_settings[\"driver\"] != opened_driver:"], ["backend: camera name follows your setting", "        \"name\": \"CAM01: Laptop Webcam\",\n        \"location\": \"Laptop webcam\",", "        \"name\": \"CAM01: \" + camera_settings[\"label\"],\n        \"location\": camera_settings[\"label\"],"]], "backend_blocks": [["backend: settings with driver and name", "def _load_camera_settings():", "def _thumbnail_data_url(frame, width=240):", "CAMERA_DRIVERS = {\"auto\": getattr(cv2, \"CAP_ANY\", 0), \"dshow\": getattr(cv2, \"CAP_DSHOW\", 700),\n                  \"msmf\": getattr(cv2, \"CAP_MSMF\", 1400)}\nCAMERA_DEFAULT_LABEL = \"Laptop webcam\"\n\n\ndef _open_camera(index, driver=\"auto\"):\n    return cv2.VideoCapture(index, CAMERA_DRIVERS.get(driver, CAMERA_DRIVERS[\"auto\"]))\n\n\ndef _clean_label(value):\n    return _clean(value, 40) or CAMERA_DEFAULT_LABEL\n\n\ndef _load_camera_settings():\n    saved = {}\n    index = os.environ.get(\"SAFESITE_CAMERA_INDEX\")\n    try:\n        if os.path.exists(CAMERA_SETTINGS_PATH):\n            with open(CAMERA_SETTINGS_PATH, \"r\", encoding=\"utf-8\") as f:\n                saved = json.load(f)\n        if index is None:\n            index = saved.get(\"index\")\n        camera_settings[\"index\"] = max(0, int(index)) if index is not None else 0\n    except Exception:\n        camera_settings[\"index\"] = 0\n    driver = os.environ.get(\"SAFESITE_CAMERA_DRIVER\") or saved.get(\"driver\") or \"auto\"\n    camera_settings[\"driver\"] = driver if driver in CAMERA_DRIVERS else \"auto\"\n    camera_settings[\"label\"] = _clean_label(saved.get(\"label\"))\n\n\ndef _save_camera_settings():\n    try:\n        with open(CAMERA_SETTINGS_PATH, \"w\", encoding=\"utf-8\") as f:\n            json.dump({\"index\": camera_settings[\"index\"], \"driver\": camera_settings[\"driver\"],\n                       \"label\": camera_settings[\"label\"]}, f)\n    except OSError as err:\n        print(\"[Camera] Could not save the camera choice: %s\" % err)\n\n\n_load_camera_settings()\n\n\n"], ["backend: probe with a driver", "def _probe_camera(index):", "def _camera_entry(", "def _probe_camera(index, driver=\"auto\"):\n    \"\"\"Opens a camera briefly. Returns (opened, last_frame_or_None).\"\"\"\n    cap = _open_camera(index, driver)\n    try:\n        if not cap.isOpened():\n            return False, None\n        frame = None\n        for _ in range(6):  # the first frames of many cameras are dark while they warm up\n            ok, grabbed = cap.read()\n            if ok:\n                frame = grabbed\n            time.sleep(0.08)\n        return True, frame\n    finally:\n        cap.release()\n\n\n"], ["backend: camera routes with driver and name", "@app.route(\"/api/v1/camera/settings\", methods=[\"GET\"])", "@app.route(\"/health\", methods=[\"GET\"])", "def _requested_driver(data):\n    driver = _clean(data.get(\"driver\"), 10).lower() or camera_settings[\"driver\"]\n    return driver if driver in CAMERA_DRIVERS else None\n\n\n@app.route(\"/api/v1/camera/settings\", methods=[\"GET\"])\n@require_role(\"ADMIN\")\ndef camera_get_settings():\n    return jsonify({\"index\": camera_settings[\"index\"], \"driver\": camera_settings[\"driver\"],\n                    \"label\": camera_settings[\"label\"], \"online\": camera_is_online()})\n\n\n@app.route(\"/api/v1/camera/scan\", methods=[\"POST\"])\n@require_role(\"ADMIN\")\ndef camera_scan():\n    data = request.get_json(silent=True) or {}\n    driver = _requested_driver(data)\n    if driver is None:\n        return jsonify({\"error\": \"Unknown camera driver.\"}), 400\n    if not camera_scan_lock.acquire(blocking=False):\n        return jsonify({\"error\": \"A camera scan is already running.\"}), 409\n    try:\n        # Camera numbers mean different devices under different drivers, so only the driver in use has an active one.\n        active = camera_settings[\"index\"] if driver == camera_settings[\"driver\"] else None\n        cameras = []\n        for index in range(CAMERA_SCAN_MAX_INDEX + 1):\n            if index == active:\n                cameras.append(_camera_entry(index, True, get_latest_frame()))\n                continue\n            opened, frame = _probe_camera(index, driver)\n            if opened:\n                cameras.append(_camera_entry(index, False, frame))\n        return jsonify(cameras)\n    finally:\n        camera_scan_lock.release()\n\n\n@app.route(\"/api/v1/camera/select\", methods=[\"POST\"])\n@require_role(\"ADMIN\")\ndef camera_select():\n    data = request.get_json(silent=True) or {}\n    driver = _requested_driver(data)\n    if driver is None:\n        return jsonify({\"error\": \"Unknown camera driver.\"}), 400\n    try:\n        index = int(data.get(\"index\"))\n    except (TypeError, ValueError):\n        return jsonify({\"error\": \"Choose a camera number.\"}), 400\n    if not 0 <= index <= CAMERA_SCAN_MAX_INDEX:\n        return jsonify({\"error\": \"Camera number must be between 0 and %d.\" % CAMERA_SCAN_MAX_INDEX}), 400\n    if index != camera_settings[\"index\"] or driver != camera_settings[\"driver\"]:\n        opened, frame = _probe_camera(index, driver)\n        if not opened or frame is None:\n            return jsonify({\"error\": \"Could not read from camera %d. Another app may be using it.\" % index}), 400\n        camera_settings[\"index\"] = index\n        camera_settings[\"driver\"] = driver\n        print(\"[Camera] Switched to camera %d (%s driver)\" % (index, driver))\n    if data.get(\"label\") is not None:\n        camera_settings[\"label\"] = _clean_label(data.get(\"label\"))\n    _save_camera_settings()\n    return jsonify({\"index\": camera_settings[\"index\"], \"driver\": camera_settings[\"driver\"],\n                    \"label\": camera_settings[\"label\"]})\n\n\n"]], "frontend_blocks": {"api": [["api: camera calls with driver and name", "export const getCameraSettings = async", "// ==========================================\n// 5. VIOLATIONS SERVICE", "export interface CameraSettings {\n  index: number;\n  driver: string;\n  label: string;\n  online: boolean;\n}\n\nexport const getCameraSettings = async (): Promise<CameraSettings> => {\n  const res = await httpClient.get('/camera/settings');\n  return res.data;\n};\n\nexport const scanCameras = async (driver?: string): Promise<CameraOption[]> => {\n  const res = await httpClient.post('/camera/scan', { driver }, { timeout: 60000 });\n  return res.data;\n};\n\nexport const selectCamera = async (\n  index: number,\n  driver: string,\n  label: string\n): Promise<{ index: number; driver: string; label: string }> => {\n  const res = await httpClient.post('/camera/select', { index, driver, label }, { timeout: 30000 });\n  return res.data;\n};\n\n"]]}, "page": "import React, { useCallback, useEffect, useState } from 'react';\nimport { Navbar } from '../../components/Navbar/Navbar';\nimport { LoadingSpinner } from '../../components/Common/LoadingSpinner';\nimport { EmptyState } from '../../components/Common/EmptyState';\nimport { useAuth } from '../../context/AuthContext';\nimport * as api from '../../services/api';\nimport { CameraOption, CameraSettings } from '../../services/api';\nimport { Camera, RefreshCw } from 'lucide-react';\n\nconst errorText = (err: any, fallback: string) => err.response?.data?.error || err.message || fallback;\n\nconst DRIVER_CHOICES = [\n  { value: 'auto', label: 'Automatic (default)' },\n  { value: 'dshow', label: 'DirectShow (try this if Iriun Webcam is missing)' },\n  { value: 'msmf', label: 'Windows Media Foundation' },\n];\n\nconst fieldClass =\n  'px-3.5 py-2.5 text-xs bg-slate-800/80 text-slate-100 placeholder-slate-500 rounded-xl border border-slate-700 focus:outline-none focus:border-cyan-500';\n\nexport const CameraSetup: React.FC = () => {\n  const { user } = useAuth();\n  const isAdmin = user?.role === 'ADMIN';\n\n  const [current, setCurrent] = useState<CameraSettings | null>(null);\n  const [cameras, setCameras] = useState<CameraOption[] | null>(null);\n  const [driver, setDriver] = useState<string>('auto');\n  const [label, setLabel] = useState<string>('');\n  const [scanning, setScanning] = useState<boolean>(false);\n  const [switchingTo, setSwitchingTo] = useState<number | null>(null);\n  const [error, setError] = useState<string>('');\n  const [notice, setNotice] = useState<string>('');\n\n  const loadSettings = useCallback(async () => {\n    try {\n      const settings = await api.getCameraSettings();\n      setCurrent(settings);\n      return settings;\n    } catch (err: any) {\n      setError(errorText(err, 'Could not read the camera settings.'));\n      return null;\n    }\n  }, []);\n\n  useEffect(() => {\n    if (!isAdmin) return;\n    void loadSettings().then((settings) => {\n      if (settings) {\n        setDriver(settings.driver);\n        setLabel(settings.label);\n      }\n    });\n  }, [isAdmin, loadSettings]);\n\n  const handleScan = async () => {\n    setScanning(true);\n    setError('');\n    setNotice('');\n    try {\n      setCameras(await api.scanCameras(driver));\n      await loadSettings();\n    } catch (err: any) {\n      setError(errorText(err, 'The camera scan failed.'));\n    } finally {\n      setScanning(false);\n    }\n  };\n\n  const handleUse = async (index: number) => {\n    setSwitchingTo(index);\n    setError('');\n    setNotice('');\n    try {\n      const result = await api.selectCamera(index, driver, label.trim());\n      setCameras((prev) => (prev ? prev.map((cam) => ({ ...cam, active: cam.index === index })) : prev));\n      setCurrent((prev) => ({ index, driver: result.driver, label: result.label, online: prev?.online ?? true }));\n      setLabel(result.label);\n      setNotice('Now using camera ' + index + ' as \"' + result.label + '\". The live view and the face watcher switch over within a few seconds.');\n    } catch (err: any) {\n      setError(errorText(err, 'Could not switch to that camera.'));\n    } finally {\n      setSwitchingTo(null);\n    }\n  };\n\n  if (!isAdmin) {\n    return (\n      <div className=\"min-h-screen bg-[#0F172A] pb-12\">\n        <Navbar title=\"Camera Setup\" subtitle=\"Choose the camera the safety monitoring uses\" />\n        <div className=\"p-8 max-w-7xl mx-auto\">\n          <EmptyState title=\"Admins only\" description=\"Only an Admin can change the site camera.\" />\n        </div>\n      </div>\n    );\n  }\n\n  return (\n    <div className=\"min-h-screen bg-[#0F172A] pb-12\">\n      <Navbar title=\"Camera Setup\" subtitle=\"Choose the camera the safety monitoring and face watcher use\" />\n\n      <div className=\"p-8 space-y-6 max-w-7xl mx-auto\">\n        <div className=\"p-5 rounded-2xl bg-slate-900 border border-slate-800 shadow-xl space-y-4\">\n          <p className=\"text-xs text-slate-300\">\n            The backend uses one camera at a time for PPE detection, the live view and unknown-face alerts. Scan, compare the\n            previews, then choose one.\n          </p>\n          <ul className=\"text-[11px] text-slate-500 list-disc pl-5 space-y-1\">\n            <li>The laptop camera shows a live picture of the room.</li>\n            <li>\n              Iriun Webcam only appears once the Iriun app is running on your phone and PC. If it is running and still\n              missing, set the driver to DirectShow and scan again.\n            </li>\n            <li>The camera in use is held by the backend, so its preview is its latest live frame.</li>\n          </ul>\n\n          <div className=\"grid grid-cols-1 md:grid-cols-2 gap-4\">\n            <div>\n              <label htmlFor=\"camera-driver\" className=\"block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5\">\n                Camera driver\n              </label>\n              <select\n                id=\"camera-driver\"\n                value={driver}\n                onChange={(e) => {\n                  setDriver(e.target.value);\n                  setCameras(null);\n                }}\n                className={fieldClass + ' w-full'}\n              >\n                {DRIVER_CHOICES.map((choice) => (\n                  <option key={choice.value} value={choice.value}>\n                    {choice.label}\n                  </option>\n                ))}\n              </select>\n            </div>\n            <div>\n              <label htmlFor=\"camera-label\" className=\"block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5\">\n                Name shown on Live Monitoring\n              </label>\n              <input\n                id=\"camera-label\"\n                type=\"text\"\n                value={label}\n                onChange={(e) => setLabel(e.target.value)}\n                placeholder=\"e.g. Iriun phone camera\"\n                maxLength={40}\n                className={fieldClass + ' w-full'}\n              />\n            </div>\n          </div>\n\n          <div className=\"flex items-center gap-3 flex-wrap\">\n            <button\n              type=\"button\"\n              onClick={() => void handleScan()}\n              disabled={scanning}\n              className=\"px-4 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-bold text-xs uppercase tracking-wider flex items-center gap-2 shadow-lg shadow-cyan-500/25 disabled:opacity-50 transition-all\"\n            >\n              <RefreshCw className={`w-4 h-4 ${scanning ? 'animate-spin' : ''}`} />\n              {scanning ? 'Scanning...' : 'Scan cameras'}\n            </button>\n            {current && (\n              <span className=\"text-xs text-slate-400\">\n                Using camera {current.index} as \"{current.label}\" ({current.online ? 'online' : 'not delivering frames'})\n              </span>\n            )}\n          </div>\n        </div>\n\n        {error && (\n          <div role=\"alert\" className=\"p-3.5 rounded-xl bg-rose-950/50 border border-rose-800/80 text-rose-300 text-xs\">\n            {error}\n          </div>\n        )}\n        {notice && (\n          <div className=\"p-3.5 rounded-xl bg-emerald-950/40 border border-emerald-800/60 text-emerald-300 text-xs\">\n            {notice}\n          </div>\n        )}\n\n        {scanning && !cameras && <LoadingSpinner message=\"Scanning for cameras. This can take up to 20 seconds...\" size=\"lg\" />}\n\n        {cameras && cameras.length === 0 && (\n          <EmptyState\n            title=\"No cameras found\"\n            description=\"Start Iriun Webcam or plug in a camera. If it is running, try the DirectShow driver and scan again.\"\n          />\n        )}\n\n        {cameras && cameras.length > 0 && (\n          <div className=\"grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5\">\n            {cameras.map((cam) => (\n              <div\n                key={cam.index}\n                className={`p-4 rounded-2xl bg-slate-900/90 border shadow-xl space-y-3 ${\n                  cam.active ? 'border-cyan-500/60' : 'border-slate-800'\n                }`}\n              >\n                <div className=\"aspect-video rounded-xl bg-slate-950 border border-slate-800 overflow-hidden flex items-center justify-center\">\n                  {cam.thumbnail ? (\n                    <img src={cam.thumbnail} alt={'Camera ' + cam.index} className=\"w-full h-full object-cover\" />\n                  ) : (\n                    <Camera className=\"w-10 h-10 text-slate-600\" />\n                  )}\n                </div>\n                <div className=\"flex items-center justify-between gap-2\">\n                  <div>\n                    <p className=\"text-sm font-bold text-slate-100\">Camera {cam.index}</p>\n                    <p className=\"text-[11px] text-slate-500\">\n                      {cam.width && cam.height ? cam.width + ' x ' + cam.height : 'No picture'}\n                    </p>\n                  </div>\n                  {cam.active && (\n                    <span className=\"px-2.5 py-0.5 rounded-full text-[10px] font-extrabold border bg-cyan-500/20 text-cyan-300 border-cyan-500/40\">\n                      IN USE\n                    </span>\n                  )}\n                </div>\n                {cam.dark && (\n                  <p className=\"text-[11px] text-amber-300\">\n                    The picture is black. A virtual camera such as Iriun may not be started yet.\n                  </p>\n                )}\n                {!cam.available && <p className=\"text-[11px] text-amber-300\">This camera is not delivering frames.</p>}\n                {!cam.active && (\n                  <button\n                    type=\"button\"\n                    disabled={!cam.available || switchingTo !== null}\n                    onClick={() => void handleUse(cam.index)}\n                    className=\"w-full px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs uppercase tracking-wider disabled:opacity-40 transition-colors\"\n                  >\n                    {switchingTo === cam.index ? 'Switching...' : 'Use this camera'}\n                  </button>\n                )}\n              </div>\n            ))}\n          </div>\n        )}\n      </div>\n    </div>\n  );\n};\n"}''')


def read_file(path):
    if not os.path.exists(path):
        sys.exit("Could not find %s. Set SAFESITE_BACKEND / SAFESITE_FRONTEND if your folders differ." % path)
    raw = open(path, "rb").read()
    bom = raw.startswith(b"\xef\xbb\xbf")
    try:
        text = raw.decode("utf-8-sig" if bom else "utf-8")
    except UnicodeDecodeError:
        sys.exit("%s is not saved as UTF-8. No changes were made." % path)
    return text.replace("\r\n", "\n"), ("utf-8-sig" if bom else "utf-8"), "\r\n" in text


def check_and_apply(label, text, edits, blocks, problems):
    """Checks every edit matches exactly once; returns the new text (or the old one if there are problems)."""
    start_len = len(problems)
    for name, old, new in edits:
        if text.count(old) != 1:
            problems.append("  - %s: expected 1 match, found %d" % (name, text.count(old)))
    for name, start, end, new in blocks:
        if text.count(start) != 1 or text.count(end) != 1 or text.find(end) < text.find(start):
            problems.append("  - %s: start/end not found exactly once" % name)
    if len(problems) > start_len:
        return text, []
    applied = []
    for name, old, new in edits:
        text = text.replace(old, new)
        applied.append(name)
    for name, start, end, new in blocks:
        i, j = text.find(start), text.find(end)
        text = text[:i] + new + text[j:]
        applied.append(name)
    return text, applied


def main():
    app_text, app_enc, app_crlf = read_file(APP_PATH)
    front = {key: read_file(path) for key, path in FRONT_PATHS.items()}

    if "CAMERA_DRIVERS" in app_text:
        print("Already patched. Nothing to do.")
        return
    if "def camera_select" not in app_text or "selectCamera" not in front["api"][0]:
        sys.exit("The camera selection patch is not applied yet. Run patch_camera_select.py first.")

    problems = []
    applied = []
    new_app, done = check_and_apply("app.py", app_text,
                                    [tuple(e) for e in DATA["backend_edits"]],
                                    [tuple(b) for b in DATA["backend_blocks"]], problems)
    applied += done
    new_front = {}
    for key, (text, enc, crlf) in front.items():
        edits = [tuple(e) for e in DATA.get("frontend_edits", {}).get(key, [])]
        blocks = [tuple(b) for b in DATA.get("frontend_blocks", {}).get(key, [])]
        new_front[key], done = check_and_apply(key, text, edits, blocks, problems)
        applied += done
    if problems:
        print("No changes were made. These edits did not match your files:")
        print("\n".join(problems))
        print("Send me this output and I will adjust the patch.")
        sys.exit(1)

    try:
        compile(new_app, "app.py", "exec")
    except SyntaxError as err:
        sys.exit("The patched app.py would not be valid Python (%s). No changes were made." % err)

    shutil.copy2(APP_PATH, os.path.join(BACKEND_DIR, "app.py.before_cameradriver.bak"))
    with open(APP_PATH, "wb") as f:
        f.write((new_app.replace("\n", "\r\n") if app_crlf else new_app).encode(app_enc))

    os.makedirs(BACKUP_FRONT, exist_ok=True)
    for key, path in FRONT_PATHS.items():
        text, enc, crlf = front[key]
        shutil.copy2(path, os.path.join(BACKUP_FRONT, os.path.basename(path)))
        out = new_front[key].replace("\n", "\r\n") if crlf else new_front[key]
        with open(path, "wb") as f:
            f.write(out.encode(enc))

    os.makedirs(os.path.dirname(PAGE_PATH), exist_ok=True)
    if os.path.exists(PAGE_PATH):
        shutil.copy2(PAGE_PATH, os.path.join(BACKUP_FRONT, "CameraSetup.tsx"))
    with open(PAGE_PATH, "wb") as f:
        f.write(DATA["page"].encode("utf-8"))
    applied.append("REPLACED pages/CameraSetup/CameraSetup.tsx")

    for line in applied:
        print("  applied: " + line)
    print("")
    print("Done. Restart the backend (Ctrl+C, then py app.py) and refresh the browser.")
    print("In Camera Setup: start Iriun, set the driver to DirectShow, then Scan cameras.")


if __name__ == "__main__":
    main()
