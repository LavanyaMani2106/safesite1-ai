from ultralytics import YOLO
import json
from datetime import datetime

# Load your trained model
model = YOLO("best.pt")

RISK_LEVELS = {
    "NO_HELMET": "HIGH",
    "NO_VEST": "MEDIUM",
    "RESTRICTED_ZONE": "CRITICAL"
}

CAMERA_ID = "CAM01"

# Two person boxes with IoU above this are treated as the same person (keep higher-confidence one)
PERSON_DEDUPE_IOU = 0.35


def iou(box1, box2):
    """Intersection-over-union of two [x1,y1,x2,y2] boxes."""
    x1, y1, x2, y2 = box1
    x3, y3, x4, y4 = box2

    ix1, iy1 = max(x1, x3), max(y1, y3)
    ix2, iy2 = min(x2, x4), min(y2, y4)

    iw, ih = max(0, ix2 - ix1), max(0, iy2 - iy1)
    intersection = iw * ih

    area1 = max(0, x2 - x1) * max(0, y2 - y1)
    area2 = max(0, x4 - x3) * max(0, y4 - y3)
    union = area1 + area2 - intersection

    return intersection / union if union > 0 else 0


def dedupe_persons(persons):
    """Remove duplicate/ghost person boxes, keeping the highest-confidence one in each overlap cluster."""
    # Sort by confidence, descending
    persons_sorted = sorted(persons, key=lambda p: p[1], reverse=True)
    kept = []

    for pbox, pconf in persons_sorted:
        is_duplicate = any(iou(pbox, kbox) > PERSON_DEDUPE_IOU for kbox, _ in kept)
        if not is_duplicate:
            kept.append((pbox, pconf))

    return kept


def center_in_zone(item_box, person_box, zone="top"):
    """
    Check whether item_box's center point falls within the expected zone of person_box.
    zone="top"  -> top 30% of person box (for helmets)
    zone="torso"-> middle 20%-80% vertically (for vests)
    Horizontally, always require the center to fall within the person's box width.
    """
    ix1, iy1, ix2, iy2 = item_box
    px1, py1, px2, py2 = person_box

    cx = (ix1 + ix2) / 2
    cy = (iy1 + iy2) / 2

    within_x = px1 <= cx <= px2
    if not within_x:
        return False

    person_height = py2 - py1
    if person_height <= 0:
        return False

    if zone == "top":
        zone_top = py1
        zone_bottom = py1 + 0.35 * person_height
        return zone_top <= cy <= zone_bottom
    elif zone == "torso":
        zone_top = py1 + 0.20 * person_height
        zone_bottom = py1 + 0.85 * person_height
        return zone_top <= cy <= zone_bottom

    return False


def process_frame(result):
    """Convert one frame's YOLO detections into standardized violation JSON."""
    violations = []
    boxes = result.boxes
    names = result.names

    raw_persons = []
    helmets = []
    vests = []

    for box in boxes:
        cls_id = int(box.cls[0])
        cls_name = names[cls_id]
        conf = float(box.conf[0])
        xyxy = box.xyxy[0].tolist()

        if cls_name == "Person":
            raw_persons.append((xyxy, conf))
        elif cls_name == "Helmet":
            helmets.append(xyxy)
        elif cls_name == "Vest":
            vests.append(xyxy)
        elif cls_name == "Non-Helmet":
            violations.append({
                "worker_id": f"W{len(violations)+1:03d}",
                "violation": "NO_HELMET",
                "confidence": round(conf, 2),
                "risk": RISK_LEVELS["NO_HELMET"],
                "camera_id": CAMERA_ID,
                "timestamp": datetime.now().isoformat()
            })

    persons = dedupe_persons(raw_persons)

    for i, (pbox, pconf) in enumerate(persons):
        worker_id = f"W{i+1:03d}"

        has_helmet = any(center_in_zone(hbox, pbox, zone="top") for hbox in helmets)
        has_vest = any(center_in_zone(vbox, pbox, zone="torso") for vbox in vests)

        if not has_helmet:
            violations.append({
                "worker_id": worker_id,
                "violation": "NO_HELMET",
                "confidence": round(pconf, 2),
                "risk": RISK_LEVELS["NO_HELMET"],
                "camera_id": CAMERA_ID,
                "timestamp": datetime.now().isoformat()
            })

        if not has_vest:
            violations.append({
                "worker_id": worker_id,
                "violation": "NO_VEST",
                "confidence": round(pconf, 2),
                "risk": RISK_LEVELS["NO_VEST"],
                "camera_id": CAMERA_ID,
                "timestamp": datetime.now().isoformat()
            })

    return violations


# Run on your test image
results = model.predict(source="test2.jpg", conf=0.3, verbose=False)

for r in results:
    boxes = r.boxes
    names = r.names

    print("\n=== RAW DETECTIONS ===")
    for box in boxes:
        cls_id = int(box.cls[0])
        cls_name = names[cls_id]
        conf = float(box.conf[0])
        xyxy = [round(c, 1) for c in box.xyxy[0].tolist()]
        print(f"{cls_name:10s} conf={conf:.2f}  box={xyxy}")

all_violations = []
for r in results:
    all_violations.extend(process_frame(r))

print("\n=== VIOLATIONS ===")
print(json.dumps(all_violations, indent=2))

with open("violations_output.json", "w") as f:
    json.dump(all_violations, f, indent=2)

print(f"\n{len(all_violations)} violations saved to violations_output.json")