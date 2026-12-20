"""
Step 2 patch for the SafeSite.AI frontend.

What it changes:
  1. Renames the wrong model name "YOLOv12" to "YOLOv8" in the UI text (your model is YOLOv8n).
  2. Evidence modal: shows the real confidence saved by the backend (or "not recorded" for older
     entries), removes the made-up 98.4% and the red box drawn at a fixed position, and shows the
     whole camera frame instead of cropping it.
  3. Adds the optional 'confidence' field to the Violation type.

How to run (script saved in the frontend folder, next to package.json):
    python patch_step2.py

Backups of every file it touches go into the step2_backup folder. If anything does not match
your files, nothing is changed.
"""
import codecs
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
BACKUP_DIR = os.path.join(HERE, "step2_backup")

MODAL = os.path.join("components", "Common", "EvidenceModal.tsx")
TYPES = os.path.join("types", "index.ts")
RENAME_FILES = [
    os.path.join("components", "CameraFeed", "CameraFeed.tsx"),
    os.path.join("components", "Navbar", "Navbar.tsx"),
    MODAL,
    os.path.join("pages", "LiveMonitoring", "LiveMonitoring.tsx"),
    os.path.join("pages", "Login", "Login.tsx"),
    os.path.join("services", "mockData.ts"),
]

OLD_NAME = "YOLOv12"
NEW_NAME = "YOLOv8"

TYPES_OLD = '''  evidenceImageUrl: string;
  notes?: string;
}

export interface AlertItem {'''
TYPES_NEW = '''  evidenceImageUrl: string;
  notes?: string;
  /** Model confidence that a person was detected in the frame (0 to 1). Missing on older entries. */
  confidence?: number | null;
}

export interface AlertItem {'''

OVERLAY_START = "{/* Overlay bounding box visualizer */}"
OVERLAY_END = '''YOLOv12 Confidence: 98.4%
              </span>
            </div>'''
OVERLAY_NEW = '''{/* Labels. The saved frame is the raw camera image, so these describe the violation and do not mark a position. */}
            <span className="absolute top-3 left-3 bg-rose-600 text-white text-[10px] font-bold px-2 py-1 rounded shadow">
              VIOLATION: {violation.violationType.replace('_', ' ')}
            </span>
            <span className="absolute bottom-3 left-3 bg-black/80 text-rose-300 text-[10px] font-mono px-2 py-1 rounded">
              {typeof violation.confidence === 'number'
                ? `Person detection confidence: ${(violation.confidence * 100).toFixed(0)}%`
                : 'Confidence not recorded (older entry)'}
            </span>'''

IMG_OLD = 'className="w-full h-80 object-cover"'
IMG_NEW = 'className="w-full h-80 object-contain bg-black"'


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
    files = {}
    for rel in set(RENAME_FILES + [MODAL, TYPES]):
        files[rel] = read_file(rel)

    if "confidence?: number | null" in files[TYPES][1]:
        print("The frontend already has this patch. Nothing to do.")
        return

    texts = {rel: info[1] for rel, info in files.items()}
    problems = []
    notes = []

    # 1. Violation type
    if texts[TYPES].count(TYPES_OLD) != 1:
        problems.append("  - types/index.ts: Violation interface not found exactly once")
    else:
        texts[TYPES] = texts[TYPES].replace(TYPES_OLD, TYPES_NEW)
        notes.append("types/index.ts: added confidence field")

    # 2. Evidence modal
    modal = texts[MODAL]
    if modal.count(OVERLAY_START) != 1 or modal.count(OVERLAY_END) != 1:
        problems.append("  - EvidenceModal.tsx: fake overlay block not found exactly once")
    elif modal.count(IMG_OLD) != 1:
        problems.append("  - EvidenceModal.tsx: image line not found exactly once")
    else:
        start = modal.index(OVERLAY_START)
        end = modal.index(OVERLAY_END, start) + len(OVERLAY_END)
        modal = modal[:start] + OVERLAY_NEW + modal[end:]
        modal = modal.replace(IMG_OLD, IMG_NEW)
        texts[MODAL] = modal
        notes.append("EvidenceModal.tsx: real confidence, fake box removed, full frame shown")

    if problems:
        print("No changes were made. These edits did not match your files:")
        print("\n".join(problems))
        print("Send me this output and I will adjust the patch.")
        sys.exit(1)

    # 3. Model name
    for rel in RENAME_FILES:
        found = texts[rel].count(OLD_NAME)
        if found:
            texts[rel] = texts[rel].replace(OLD_NAME, NEW_NAME)
            notes.append("%s: renamed %d mention(s) of %s" % (os.path.basename(rel), found, OLD_NAME))

    if "98.4" in texts[MODAL]:
        print("The fake 98.4% is still in EvidenceModal.tsx. No changes were made.")
        sys.exit(1)

    # Write everything (backups first)
    os.makedirs(BACKUP_DIR, exist_ok=True)
    for rel, (path, original, encoding, crlf) in files.items():
        if texts[rel] == original:
            continue
        shutil.copy2(path, os.path.join(BACKUP_DIR, os.path.basename(path)))
        out = texts[rel].replace("\n", "\r\n") if crlf else texts[rel]
        with open(path, "wb") as f:
            f.write(out.encode(encoding))

    for line in notes:
        print("  applied: " + line)
    print("")
    print("Done. Backups are in the step2_backup folder.")
    print("The running frontend reloads by itself; refresh the browser page.")


if __name__ == "__main__":
    main()
