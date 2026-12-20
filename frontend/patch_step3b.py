"""
Step 3B patch for the SafeSite.AI frontend: the Live Monitoring page shows your real webcam.

What it changes:
  1. services/api.ts: getCameras() and getLiveDetections() ask the backend first (the real webcam),
     and fall back to the old sample data only if the backend is not reachable.
  2. components/CameraFeed/CameraFeed.tsx: shows the live video stream from the backend. The backend
     draws the detection boxes onto the video, so the "YOLO Overlay" button asks for the stream
     with or without them. Sample cameras with ordinary pictures behave exactly as before.
  3. pages/LiveMonitoring/LiveMonitoring.tsx: refreshes the detection panel and the badges on the
     video every 1.5 seconds, and shows how many people the camera sees.

How to run (script saved in the frontend folder, next to package.json):
    python patch_step3b.py

Backups of every file it touches go into the step3_backup folder. If anything does not match
your files, nothing is changed.
"""
import codecs
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
BACKUP_DIR = os.path.join(HERE, "step3_backup")

API = os.path.join("services", "api.ts")
FEED = os.path.join("components", "CameraFeed", "CameraFeed.tsx")
PAGE = os.path.join("pages", "LiveMonitoring", "LiveMonitoring.tsx")

EDITS = {API: [], FEED: [], PAGE: []}


def edit(rel, name, old, new):
    EDITS[rel].append((name, old, new))


# ---- services/api.ts ------------------------------------------------------------------
edit(API, "api.ts: getCameras asks the backend first",
     '''export const getCameras = async (): Promise<CameraFeedInfo[]> => {
  if (!USE_MOCK_DATA) {
    const res = await httpClient.get('/cameras');
    return res.data;
  }
  return simulateLatency(MOCK_CAMERAS);
};''',
     '''export const getCameras = async (): Promise<CameraFeedInfo[]> => {
  // Live backend first (the real webcam); sample cameras only if the backend is not reachable.
  try {
    const res = await httpClient.get('/cameras');
    return res.data;
  } catch (err) {
    console.error('Failed to fetch live cameras, falling back to mock data:', err);
    return simulateLatency(MOCK_CAMERAS);
  }
};''')

edit(API, "api.ts: getLiveDetections asks the backend first",
     '''export const getLiveDetections = async (cameraId: string): Promise<DetectionEvent> => {
  if (!USE_MOCK_DATA) {
    const res = await httpClient.get(`/cameras/${cameraId}/detections`);
    return res.data;
  }
  const event = { ...MOCK_DETECTION_EVENT, cameraId };
  return simulateLatency(event, 150);
};''',
     '''export const getLiveDetections = async (cameraId: string): Promise<DetectionEvent> => {
  try {
    const res = await httpClient.get(`/cameras/${cameraId}/detections`);
    return res.data;
  } catch (err) {
    console.error('Failed to fetch live detections, falling back to mock data:', err);
    const event = { ...MOCK_DETECTION_EVENT, cameraId };
    return simulateLatency(event, 150);
  }
};''')

# ---- components/CameraFeed/CameraFeed.tsx ----------------------------------------------
edit(FEED, "CameraFeed.tsx: work out the video address",
     '''  return (
    <div
      onClick={onSelect}''',
     '''  // A live camera serves a real video stream from the backend, and the backend draws the detection
  // boxes onto it, so the overlay button just asks for the stream with or without them.
  const isLiveStream = camera.streamPlaceholderUrl?.includes('/stream') ?? false;
  const imageSrc = isLiveStream
    ? `${camera.streamPlaceholderUrl}?overlay=${overlaysEnabled ? 1 : 0}`
    : camera.streamPlaceholderUrl;

  return (
    <div
      onClick={onSelect}''')

edit(FEED, "CameraFeed.tsx: show the stream",
     '''        <img
          src={camera.streamPlaceholderUrl}
          alt={camera.name}
          className="w-full h-full object-cover opacity-90 group-hover:scale-105 transition-transform duration-700"
        />''',
     '''        <img
          src={imageSrc}
          alt={camera.name}
          className={
            isLiveStream
              ? 'w-full h-full object-contain bg-black'
              : 'w-full h-full object-cover opacity-90 group-hover:scale-105 transition-transform duration-700'
          }
        />''')

# ---- pages/LiveMonitoring/LiveMonitoring.tsx -------------------------------------------
edit(PAGE, "LiveMonitoring.tsx: type with person count",
     '''export const LiveMonitoring: React.FC = () => {''',
     '''// The backend also reports how many people the camera currently sees.
type LiveDetectionEvent = DetectionEvent & { personCount?: number };

export const LiveMonitoring: React.FC = () => {''')

edit(PAGE, "LiveMonitoring.tsx: state uses that type",
     '''const [detectionEvent, setDetectionEvent] = useState<DetectionEvent | null>(null);''',
     '''const [detectionEvent, setDetectionEvent] = useState<LiveDetectionEvent | null>(null);''')

edit(PAGE, "LiveMonitoring.tsx: refresh every 1.5 seconds",
     '''  useEffect(() => {
    fetchLiveFeeds();
  }, [initialCamId]);''',
     '''  useEffect(() => {
    fetchLiveFeeds();
  }, [initialCamId]);

  // Refresh the detection panel and the badges on the video every 1.5 seconds while this page is open.
  useEffect(() => {
    if (!selectedCamera) return;
    const camId = selectedCamera.id;
    let cancelled = false;

    const timer = setInterval(async () => {
      try {
        const detection = (await api.getLiveDetections(camId)) as LiveDetectionEvent;
        if (cancelled) return;
        setDetectionEvent(detection);
        setSelectedCamera((prev) =>
          prev && prev.id === camId
            ? {
                ...prev,
                currentRiskLevel: detection.riskLevel ?? prev.currentRiskLevel,
                activeWorkersCount: detection.personCount ?? prev.activeWorkersCount,
              }
            : prev
        );
      } catch (err) {
        // keep the last reading if one request fails
      }
    }, 1500);

    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [selectedCamera?.id]);''')

edit(PAGE, "LiveMonitoring.tsx: people in frame",
     '''{/* Live Indicators List */}''',
     '''{typeof detectionEvent?.personCount === 'number' && (
                  <p className="text-center text-[11px] text-slate-400">
                    {detectionEvent.personCount === 0
                      ? 'No person in frame'
                      : `${detectionEvent.personCount} person(s) in frame`}
                  </p>
                )}

                {/* Live Indicators List */}''')


def read_file(rel):
    path = os.path.join(SRC, rel)
    if not os.path.exists(path):
        sys.exit("Could not find src\\%s. Save this script in the frontend folder "
                 "(next to package.json) and run it again." % rel)
    raw = open(path, "rb").read()
    encoding = "utf-8-sig" if raw.startswith(codecs.BOM_UTF8) else "utf-8"
    try:
        text = raw.decode(encoding)
    except UnicodeDecodeError:
        sys.exit("src\\%s is not saved as UTF-8. No changes were made." % rel)
    crlf = "\r\n" in text
    return path, text.replace("\r\n", "\n"), encoding, crlf


def main():
    files = {rel: read_file(rel) for rel in EDITS}

    if "Failed to fetch live cameras" in files[API][1]:
        print("The frontend already has this patch. Nothing to do.")
        return

    texts = {rel: info[1] for rel, info in files.items()}
    problems = []
    for rel, edits in EDITS.items():
        for name, old, new in edits:
            found = texts[rel].count(old)
            if found != 1:
                problems.append("  - %s: expected 1 match, found %d" % (name, found))
    if problems:
        print("No changes were made. These edits did not match your files:")
        print("\n".join(problems))
        print("Send me this output and I will adjust the patch.")
        sys.exit(1)

    notes = []
    for rel, edits in EDITS.items():
        for name, old, new in edits:
            texts[rel] = texts[rel].replace(old, new)
            notes.append(name)

    os.makedirs(BACKUP_DIR, exist_ok=True)
    for rel, (path, original, encoding, crlf) in files.items():
        shutil.copy2(path, os.path.join(BACKUP_DIR, os.path.basename(path)))
        out = texts[rel].replace("\n", "\r\n") if crlf else texts[rel]
        with open(path, "wb") as f:
            f.write(out.encode(encoding))

    for line in notes:
        print("  applied: " + line)
    print("")
    print("Done. Backups are in the step3_backup folder.")
    print("The running frontend reloads by itself; refresh the browser page.")


if __name__ == "__main__":
    main()
