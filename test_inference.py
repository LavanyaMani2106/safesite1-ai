from ultralytics import YOLO

# Load your trained model
model = YOLO("best.pt")

# Test on your webcam
results = model.predict(source=0, show=True, conf=0.5)