"""
Camera selection patch for SafeSite.AI.

Backend (app.py):
  - the safety monitoring and the unknown-face watcher use the camera you choose (not always camera 0)
  - the choice is remembered in camera_settings.json and survives restarts
  - Admin routes: /api/v1/camera/settings, /camera/scan (previews of every camera), /camera/select
Frontend:
  - new "Camera Setup" page (Admins only) with live previews and a "Use this camera" button
  - the register page gets a camera dropdown, remembers your choice, and warns when the picture is black

Run it from anywhere (restart the backend afterwards):
    py patch_camera_select.py

The folders default to your usual ones. To override: set SAFESITE_BACKEND / SAFESITE_FRONTEND.
Backups: app.py.before_camera.bak and the step_camera_backup folder (frontend).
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
    "app": os.path.join(SRC, "App.tsx"),
    "sidebar": os.path.join(SRC, "components", "Sidebar", "Sidebar.tsx"),
    "register": os.path.join(SRC, "pages", "Register", "Register.tsx"),
}
PAGE_PATH = os.path.join(SRC, "pages", "CameraSetup", "CameraSetup.tsx")
BACKUP_FRONT = os.path.join(FRONTEND_DIR, "step_camera_backup")

DATA = json.loads(r'''{"backend_edits": [["backend: remember the opened camera", "    cap = None\n    failed_reads = 0\n    retry_seconds = 2.0\n", "    cap = None\n    opened_index = camera_settings[\"index\"]\n    failed_reads = 0\n    retry_seconds = 2.0\n"], ["backend: open the chosen camera", "            cap = cv2.VideoCapture(0)", "            opened_index = camera_settings[\"index\"]\n            cap = cv2.VideoCapture(opened_index)"], ["backend: switch when the choice changes", "        ret, frame = cap.read()\n        if not ret:", "        if camera_settings[\"index\"] != opened_index:\n            print(\"[Webcam Loop] Camera choice changed. Switching camera...\")\n            cap.release()\n            cap = None\n            continue\n\n        ret, frame = cap.read()\n        if not ret:"], ["backend: camera selection routes", "@app.route(\"/health\", methods=[\"GET\"])", "# =============================================================================================\n# Camera selection: choose which camera the safety monitoring and site watcher use\n# =============================================================================================\nCAMERA_SETTINGS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), \"camera_settings.json\")\nCAMERA_SCAN_MAX_INDEX = 5    # cameras 0 to 5 are tried when scanning\nCAMERA_DARK_LEVEL = 12       # an image darker than this (0-255) is treated as black\ncamera_settings = {\"index\": 0}\ncamera_scan_lock = threading.Lock()\n\n\ndef _load_camera_settings():\n    index = os.environ.get(\"SAFESITE_CAMERA_INDEX\")\n    try:\n        if index is None and os.path.exists(CAMERA_SETTINGS_PATH):\n            with open(CAMERA_SETTINGS_PATH, \"r\", encoding=\"utf-8\") as f:\n                index = json.load(f).get(\"index\")\n        camera_settings[\"index\"] = max(0, int(index)) if index is not None else 0\n    except Exception:\n        camera_settings[\"index\"] = 0\n\n\ndef _save_camera_settings():\n    try:\n        with open(CAMERA_SETTINGS_PATH, \"w\", encoding=\"utf-8\") as f:\n            json.dump({\"index\": camera_settings[\"index\"]}, f)\n    except OSError as err:\n        print(\"[Camera] Could not save the camera choice: %s\" % err)\n\n\n_load_camera_settings()\n\n\ndef _thumbnail_data_url(frame, width=240):\n    import base64\n    height, original_width = frame.shape[:2]\n    scale = width / float(original_width)\n    small = cv2.resize(frame, (width, max(1, int(height * scale))), interpolation=cv2.INTER_AREA)\n    ok, buffer = cv2.imencode(\".jpg\", small, [cv2.IMWRITE_JPEG_QUALITY, 70])\n    if not ok:\n        return None\n    return \"data:image/jpeg;base64,\" + base64.b64encode(buffer.tobytes()).decode(\"ascii\")\n\n\ndef _probe_camera(index):\n    \"\"\"Opens a camera briefly. Returns (opened, last_frame_or_None).\"\"\"\n    cap = cv2.VideoCapture(index)\n    try:\n        if not cap.isOpened():\n            return False, None\n        frame = None\n        for _ in range(6):  # the first frames of many cameras are dark while they warm up\n            ok, grabbed = cap.read()\n            if ok:\n                frame = grabbed\n            time.sleep(0.08)\n        return True, frame\n    finally:\n        cap.release()\n\n\ndef _camera_entry(index, active, frame):\n    entry = {\"index\": index, \"active\": active, \"available\": frame is not None, \"thumbnail\": None,\n             \"width\": None, \"height\": None, \"dark\": False}\n    if frame is not None:\n        entry[\"thumbnail\"] = _thumbnail_data_url(frame)\n        entry[\"height\"], entry[\"width\"] = frame.shape[:2]\n        entry[\"dark\"] = float(frame.mean()) < CAMERA_DARK_LEVEL\n    return entry\n\n\n@app.route(\"/api/v1/camera/settings\", methods=[\"GET\"])\n@require_role(\"ADMIN\")\ndef camera_get_settings():\n    return jsonify({\"index\": camera_settings[\"index\"], \"online\": camera_is_online()})\n\n\n@app.route(\"/api/v1/camera/scan\", methods=[\"POST\"])\n@require_role(\"ADMIN\")\ndef camera_scan():\n    if not camera_scan_lock.acquire(blocking=False):\n        return jsonify({\"error\": \"A camera scan is already running.\"}), 409\n    try:\n        active = camera_settings[\"index\"]\n        cameras = []\n        for index in range(CAMERA_SCAN_MAX_INDEX + 1):\n            if index == active:\n                cameras.append(_camera_entry(index, True, get_latest_frame()))\n                continue\n            opened, frame = _probe_camera(index)\n            if opened:\n                cameras.append(_camera_entry(index, False, frame))\n        return jsonify(cameras)\n    finally:\n        camera_scan_lock.release()\n\n\n@app.route(\"/api/v1/camera/select\", methods=[\"POST\"])\n@require_role(\"ADMIN\")\ndef camera_select():\n    data = request.get_json(silent=True) or {}\n    try:\n        index = int(data.get(\"index\"))\n    except (TypeError, ValueError):\n        return jsonify({\"error\": \"Choose a camera number.\"}), 400\n    if not 0 <= index <= CAMERA_SCAN_MAX_INDEX:\n        return jsonify({\"error\": \"Camera number must be between 0 and %d.\" % CAMERA_SCAN_MAX_INDEX}), 400\n    if index != camera_settings[\"index\"]:\n        opened, frame = _probe_camera(index)\n        if not opened or frame is None:\n            return jsonify({\"error\": \"Could not read from camera %d. Another app may be using it.\" % index}), 400\n        camera_settings[\"index\"] = index\n        _save_camera_settings()\n        print(\"[Camera] Switched to camera %d\" % index)\n    return jsonify({\"index\": camera_settings[\"index\"]})\n\n\n@app.route(\"/health\", methods=[\"GET\"])"]], "frontend_edits": {"api": [["api: camera calls", "// ==========================================\n// 5. VIOLATIONS SERVICE", "// ==========================================\n// CAMERA SETUP (Admin only): choose which camera the backend uses\n// ==========================================\nexport interface CameraOption {\n  index: number;\n  active: boolean;\n  available: boolean;\n  thumbnail: string | null;\n  width: number | null;\n  height: number | null;\n  /** True when the picture is (nearly) black, e.g. a virtual camera that has not been started. */\n  dark: boolean;\n}\n\nexport const getCameraSettings = async (): Promise<{ index: number; online: boolean }> => {\n  const res = await httpClient.get('/camera/settings');\n  return res.data;\n};\n\nexport const scanCameras = async (): Promise<CameraOption[]> => {\n  const res = await httpClient.post('/camera/scan', undefined, { timeout: 60000 });\n  return res.data;\n};\n\nexport const selectCamera = async (index: number): Promise<{ index: number }> => {\n  const res = await httpClient.post('/camera/select', { index }, { timeout: 30000 });\n  return res.data;\n};\n\n// ==========================================\n// 5. VIOLATIONS SERVICE"]], "app": [["app: import CameraSetup", "import { SiteAccess } from './pages/SiteAccess/SiteAccess';", "import { SiteAccess } from './pages/SiteAccess/SiteAccess';\nimport { CameraSetup } from './pages/CameraSetup/CameraSetup';"], ["app: /camera route", "<Route path=\"/access\" element={<SiteAccess />} />", "<Route path=\"/access\" element={<SiteAccess />} />\n            <Route path=\"/camera\" element={<CameraSetup />} />"]], "sidebar": [["sidebar: icon import", "  ShieldAlert,\n  LogOut,", "  ShieldAlert,\n  Settings,\n  LogOut,"], ["sidebar: Camera Setup item", "    { label: 'Site Access', path: '/access', icon: ShieldAlert, adminOnly: true },\n  ];", "    { label: 'Site Access', path: '/access', icon: ShieldAlert, adminOnly: true },\n    { label: 'Camera Setup', path: '/camera', icon: Settings, adminOnly: true },\n  ];"]], "register": [["register: remembered camera key", "const MAX_PHOTO_BYTES = 3 * 1024 * 1024;\n", "const MAX_PHOTO_BYTES = 3 * 1024 * 1024;\nconst SAVED_CAMERA_KEY = 'safesite_camera_id';\n"], ["register: camera list state", "  const [cameraOn, setCameraOn] = useState<boolean>(false);\n", "  const [cameraOn, setCameraOn] = useState<boolean>(false);\n  const [cameras, setCameras] = useState<MediaDeviceInfo[]>([]);\n  const [cameraId, setCameraId] = useState<string>('');\n"], ["register: Open camera button", "<button type=\"button\" onClick={startCamera} className={secondaryButton}>", "<button type=\"button\" onClick={() => void startCamera()} className={secondaryButton}>"], ["register: black picture check", "    canvas.getContext('2d')?.drawImage(video, 0, 0);\n", "    const context = canvas.getContext('2d');\n    context?.drawImage(video, 0, 0);\n    if (context) {\n      const pixels = context.getImageData(0, 0, canvas.width, canvas.height).data;\n      let total = 0;\n      let samples = 0;\n      for (let i = 0; i < pixels.length; i += 4 * 97) {\n        total += pixels[i] + pixels[i + 1] + pixels[i + 2];\n        samples += 3;\n      }\n      if (samples > 0 && total / samples < 12) {\n        setError('The camera picture is black. Choose a different camera from the list, or start the camera app (for example Iriun Webcam).');\n        return;\n      }\n    }\n"], ["register: camera dropdown", "                  <div className=\"flex items-center gap-2 mt-3\">\n", "                  {cameras.length > 1 && (\n                    <select\n                      value={cameraId}\n                      onChange={(e) => void switchCamera(e.target.value)}\n                      aria-label=\"Camera\"\n                      className=\"mt-3 w-full px-3 py-2 text-xs bg-slate-800 text-slate-200 rounded-xl border border-slate-700 focus:outline-none focus:border-cyan-500\"\n                    >\n                      {cameras.map((cam, i) => (\n                        <option key={cam.deviceId || i} value={cam.deviceId}>\n                          {cam.label || 'Camera ' + (i + 1)}\n                        </option>\n                      ))}\n                    </select>\n                  )}\n                  <div className=\"flex items-center gap-2 mt-3\">\n"]]}, "frontend_blocks": {"register": [["register: choose camera and remember it", "  const startCamera = async () => {", "  const clearPhoto = () => {", "  const startCamera = async (preferredId?: string) => {\n    setError('');\n    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {\n      setError('This browser cannot open the camera here. Use Chrome or Edge at http://localhost:3000.');\n      return;\n    }\n    let wanted = preferredId ?? cameraId;\n    if (!wanted) {\n      try {\n        wanted = localStorage.getItem(SAVED_CAMERA_KEY) || '';\n      } catch {\n        wanted = '';\n      }\n    }\n    const sizes = { width: { ideal: 640 }, height: { ideal: 480 } };\n    try {\n      let stream: MediaStream;\n      try {\n        stream = await navigator.mediaDevices.getUserMedia({\n          video: wanted ? { deviceId: { exact: wanted }, ...sizes } : { facingMode: 'user', ...sizes },\n          audio: false,\n        });\n      } catch (firstError) {\n        if (!wanted) throw firstError;\n        // The remembered camera is gone (unplugged, or its app is closed): fall back to the default camera.\n        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user', ...sizes }, audio: false });\n      }\n      streamRef.current = stream;\n      const activeId = stream.getVideoTracks()[0]?.getSettings().deviceId || '';\n      setCameraId(activeId);\n      try {\n        if (activeId) localStorage.setItem(SAVED_CAMERA_KEY, activeId);\n      } catch {\n        // Remembering the camera is optional.\n      }\n      try {\n        const devices = await navigator.mediaDevices.enumerateDevices();\n        setCameras(devices.filter((device) => device.kind === 'videoinput'));\n      } catch {\n        // The camera list is optional.\n      }\n      setCameraOn(true);\n    } catch {\n      setError('Could not open the camera. Allow camera access for this site in the browser, then try again.');\n    }\n  };\n\n  const switchCamera = async (id: string) => {\n    stopCamera();\n    clearPhoto();\n    await startCamera(id);\n  };\n\n"]]}, "page": "import React, { useCallback, useEffect, useState } from 'react';\nimport { Navbar } from '../../components/Navbar/Navbar';\nimport { LoadingSpinner } from '../../components/Common/LoadingSpinner';\nimport { EmptyState } from '../../components/Common/EmptyState';\nimport { useAuth } from '../../context/AuthContext';\nimport * as api from '../../services/api';\nimport { CameraOption } from '../../services/api';\nimport { Camera, RefreshCw } from 'lucide-react';\n\nconst errorText = (err: any, fallback: string) => err.response?.data?.error || err.message || fallback;\n\nexport const CameraSetup: React.FC = () => {\n  const { user } = useAuth();\n  const isAdmin = user?.role === 'ADMIN';\n\n  const [current, setCurrent] = useState<{ index: number; online: boolean } | null>(null);\n  const [cameras, setCameras] = useState<CameraOption[] | null>(null);\n  const [scanning, setScanning] = useState<boolean>(false);\n  const [switchingTo, setSwitchingTo] = useState<number | null>(null);\n  const [error, setError] = useState<string>('');\n  const [notice, setNotice] = useState<string>('');\n\n  const loadSettings = useCallback(async () => {\n    try {\n      setCurrent(await api.getCameraSettings());\n    } catch (err: any) {\n      setError(errorText(err, 'Could not read the camera settings.'));\n    }\n  }, []);\n\n  useEffect(() => {\n    if (isAdmin) void loadSettings();\n  }, [isAdmin, loadSettings]);\n\n  const handleScan = async () => {\n    setScanning(true);\n    setError('');\n    setNotice('');\n    try {\n      setCameras(await api.scanCameras());\n      await loadSettings();\n    } catch (err: any) {\n      setError(errorText(err, 'The camera scan failed.'));\n    } finally {\n      setScanning(false);\n    }\n  };\n\n  const handleUse = async (index: number) => {\n    setSwitchingTo(index);\n    setError('');\n    setNotice('');\n    try {\n      await api.selectCamera(index);\n      setCameras((prev) => (prev ? prev.map((cam) => ({ ...cam, active: cam.index === index })) : prev));\n      setCurrent((prev) => ({ index, online: prev?.online ?? true }));\n      setNotice('Now using camera ' + index + '. The live view and the face watcher switch over within a few seconds.');\n    } catch (err: any) {\n      setError(errorText(err, 'Could not switch to that camera.'));\n    } finally {\n      setSwitchingTo(null);\n    }\n  };\n\n  if (!isAdmin) {\n    return (\n      <div className=\"min-h-screen bg-[#0F172A] pb-12\">\n        <Navbar title=\"Camera Setup\" subtitle=\"Choose the camera the safety monitoring uses\" />\n        <div className=\"p-8 max-w-7xl mx-auto\">\n          <EmptyState title=\"Admins only\" description=\"Only an Admin can change the site camera.\" />\n        </div>\n      </div>\n    );\n  }\n\n  return (\n    <div className=\"min-h-screen bg-[#0F172A] pb-12\">\n      <Navbar title=\"Camera Setup\" subtitle=\"Choose the camera the safety monitoring and face watcher use\" />\n\n      <div className=\"p-8 space-y-6 max-w-7xl mx-auto\">\n        <div className=\"p-5 rounded-2xl bg-slate-900 border border-slate-800 shadow-xl space-y-3\">\n          <p className=\"text-xs text-slate-300\">\n            The backend uses one camera at a time for PPE detection, the live view and unknown-face alerts. Click{' '}\n            <span className=\"font-semibold text-slate-100\">Scan cameras</span>, compare the previews, then choose one.\n          </p>\n          <ul className=\"text-[11px] text-slate-500 list-disc pl-5 space-y-1\">\n            <li>The laptop camera shows a live picture of the room.</li>\n            <li>\n              Iriun Webcam shows a black screen with \"Please start Iriun Webcam\" until the Iriun app is running on your\n              phone and PC.\n            </li>\n            <li>The camera in use is held by the backend, so its preview is its latest live frame.</li>\n          </ul>\n          <div className=\"flex items-center gap-3 flex-wrap\">\n            <button\n              type=\"button\"\n              onClick={() => void handleScan()}\n              disabled={scanning}\n              className=\"px-4 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-bold text-xs uppercase tracking-wider flex items-center gap-2 shadow-lg shadow-cyan-500/25 disabled:opacity-50 transition-all\"\n            >\n              <RefreshCw className={`w-4 h-4 ${scanning ? 'animate-spin' : ''}`} />\n              {scanning ? 'Scanning...' : 'Scan cameras'}\n            </button>\n            {current && (\n              <span className=\"text-xs text-slate-400\">\n                Using camera {current.index} ({current.online ? 'online' : 'not delivering frames'})\n              </span>\n            )}\n          </div>\n        </div>\n\n        {error && (\n          <div role=\"alert\" className=\"p-3.5 rounded-xl bg-rose-950/50 border border-rose-800/80 text-rose-300 text-xs\">\n            {error}\n          </div>\n        )}\n        {notice && (\n          <div className=\"p-3.5 rounded-xl bg-emerald-950/40 border border-emerald-800/60 text-emerald-300 text-xs\">\n            {notice}\n          </div>\n        )}\n\n        {scanning && !cameras && <LoadingSpinner message=\"Scanning for cameras. This can take up to 20 seconds...\" size=\"lg\" />}\n\n        {cameras && cameras.length === 0 && (\n          <EmptyState title=\"No cameras found\" description=\"Plug in a camera or start Iriun Webcam, then scan again.\" />\n        )}\n\n        {cameras && cameras.length > 0 && (\n          <div className=\"grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5\">\n            {cameras.map((cam) => (\n              <div\n                key={cam.index}\n                className={`p-4 rounded-2xl bg-slate-900/90 border shadow-xl space-y-3 ${\n                  cam.active ? 'border-cyan-500/60' : 'border-slate-800'\n                }`}\n              >\n                <div className=\"aspect-video rounded-xl bg-slate-950 border border-slate-800 overflow-hidden flex items-center justify-center\">\n                  {cam.thumbnail ? (\n                    <img src={cam.thumbnail} alt={'Camera ' + cam.index} className=\"w-full h-full object-cover\" />\n                  ) : (\n                    <Camera className=\"w-10 h-10 text-slate-600\" />\n                  )}\n                </div>\n                <div className=\"flex items-center justify-between gap-2\">\n                  <div>\n                    <p className=\"text-sm font-bold text-slate-100\">Camera {cam.index}</p>\n                    <p className=\"text-[11px] text-slate-500\">\n                      {cam.width && cam.height ? cam.width + ' x ' + cam.height : 'No picture'}\n                    </p>\n                  </div>\n                  {cam.active && (\n                    <span className=\"px-2.5 py-0.5 rounded-full text-[10px] font-extrabold border bg-cyan-500/20 text-cyan-300 border-cyan-500/40\">\n                      IN USE\n                    </span>\n                  )}\n                </div>\n                {cam.dark && (\n                  <p className=\"text-[11px] text-amber-300\">\n                    The picture is black. A virtual camera such as Iriun may not be started yet.\n                  </p>\n                )}\n                {!cam.available && <p className=\"text-[11px] text-amber-300\">This camera is not delivering frames.</p>}\n                {!cam.active && (\n                  <button\n                    type=\"button\"\n                    disabled={!cam.available || switchingTo !== null}\n                    onClick={() => void handleUse(cam.index)}\n                    className=\"w-full px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs uppercase tracking-wider disabled:opacity-40 transition-colors\"\n                  >\n                    {switchingTo === cam.index ? 'Switching...' : 'Use this camera'}\n                  </button>\n                )}\n              </div>\n            ))}\n          </div>\n        )}\n      </div>\n    </div>\n  );\n};\n"}''')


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

    if "def camera_select" in app_text:
        print("Already patched. Nothing to do.")
        return
    if "def access_watcher_loop" not in app_text or "getAccessAlerts" not in front["api"][0]:
        sys.exit("The site access patches are not applied yet. Run patch_access_backend.py and "
                 "patch_access_frontend.py first.")
    if "startCamera" not in front["register"][0]:
        sys.exit("The face registration patch is missing from the Register page. Run patch_face_frontend.py first.")

    problems = []
    applied = []
    new_app, done = check_and_apply("app.py", app_text,
                                    [tuple(e) for e in DATA["backend_edits"]], [], problems)
    applied += done
    new_front = {}
    for key, (text, enc, crlf) in front.items():
        edits = [tuple(e) for e in DATA["frontend_edits"].get(key, [])]
        blocks = [tuple(b) for b in DATA["frontend_blocks"].get(key, [])]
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

    shutil.copy2(APP_PATH, os.path.join(BACKEND_DIR, "app.py.before_camera.bak"))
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
    with open(PAGE_PATH, "wb") as f:
        f.write(DATA["page"].encode("utf-8"))
    applied.append("NEW pages/CameraSetup/CameraSetup.tsx")

    for line in applied:
        print("  applied: " + line)
    print("")
    print("Done. Restart the backend (Ctrl+C, then py app.py) and refresh the browser.")
    print("Then open Camera Setup in the sidebar and click Scan cameras.")


if __name__ == "__main__":
    main()
