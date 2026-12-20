"""
Checks that face recognition works on this computer, using the same models and rules as the backend.

Put it next to app.py, then run it with two photos:
    py face_selfcheck.py photo_of_person_1.jpg another_photo_of_person_1.jpg   -> should say MATCH
    py face_selfcheck.py photo_of_person_1.jpg photo_of_person_2.jpg           -> should say NO MATCH
"""
import os
import sys

import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
YUNET = os.path.join(HERE, "models", "face_detection_yunet_2023mar.onnx")
SFACE = os.path.join(HERE, "models", "face_recognition_sface_2021dec.onnx")
THRESHOLD = 0.363
MAX_SIDE = 960


def face_feature(path, detector, recognizer):
    image = cv2.imread(path)
    if image is None:
        print("  %s: could not open this image" % path)
        return None
    height, width = image.shape[:2]
    scale = MAX_SIDE / float(max(height, width))
    if scale < 1:
        image = cv2.resize(image, (max(1, int(width * scale)), max(1, int(height * scale))),
                           interpolation=cv2.INTER_AREA)
        height, width = image.shape[:2]
    detector.setInputSize((width, height))
    _, faces = detector.detect(image)
    if faces is None or len(faces) == 0:
        print("  %s: NO FACE FOUND" % path)
        return None
    face = max(faces, key=lambda f: float(f[2]) * float(f[3]))
    print("  %s: %d face(s) found, using the largest (%d x %d px, confidence %.2f)"
          % (path, len(faces), face[2], face[3], face[-1]))
    return recognizer.feature(recognizer.alignCrop(image, face))


def main():
    print("OpenCV version:", cv2.__version__)
    for model in (YUNET, SFACE):
        if not os.path.exists(model):
            sys.exit("Missing model file: %s" % model)
        print("  found %s (%d bytes)" % (os.path.basename(model), os.path.getsize(model)))
    if len(sys.argv) != 3:
        sys.exit("Now run it with two photos:  py face_selfcheck.py first.jpg second.jpg")
    detector = cv2.FaceDetectorYN.create(YUNET, "", (320, 320), 0.8, 0.3, 5000)
    recognizer = cv2.FaceRecognizerSF.create(SFACE, "")
    first = face_feature(sys.argv[1], detector, recognizer)
    second = face_feature(sys.argv[2], detector, recognizer)
    if first is None or second is None:
        sys.exit("A face is needed in both photos.")
    score = recognizer.match(first, second, cv2.FaceRecognizerSF_FR_COSINE)
    print("")
    print("Similarity score: %.3f (a match needs %.3f or more)" % (score, THRESHOLD))
    print("RESULT: " + ("MATCH - same person" if score >= THRESHOLD else "NO MATCH - different people"))


if __name__ == "__main__":
    main()
