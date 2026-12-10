# Agrova Machine Learning Models

This directory contains the edge intelligence models for the Agrova autonomous agricultural rover system:

1. **Model 1: Plant Disease Classification Model** (`plant_disease_model.py`, `shufflenet_v2_x0_5-model-63.pth`, `labels.json`)
2. **Model 2: Crop Treatment Advisory Model** (`crop_advisory.py`, `advisory.json`)

---

## 1. Model 1: Plant Disease Classification (ShuffleNet V2 x0.5)

### Overview
A lightweight convolutional neural network optimized for low-latency inference on the rover's onboard edge computer (e.g., Raspberry Pi 5, Jetson Orin Nano).

- **Architecture:** ShuffleNet V2 ($0.5\times$ width multiplier) trained via **PDDD-PreTrain** (120 classes in `class_indices.json`)
- **Input Resolution:** $224 \times 224 \times 3$ (`Resize(256)` $\rightarrow$ `CenterCrop(224)`)
- **PDDD Normalization:** mean `[0.416, 0.468, 0.355]` and std `[0.210, 0.206, 0.213]`
- **Classes:** 120 PDDD categories (`class_indices.json`) mapped semantically to 38 PlantVillage classes (`labels.json`) across 14 crops (Apple, Blueberry, Cherry, Corn, Grape, Orange, Peach, Bell Pepper, Potato, Raspberry, Soybean, Squash, Strawberry, Tomato).
- **Weights Checkpoint:** `shufflenet_v2_x0_5-model-63.pth` ($\approx 2.0\text{ MB}$)
- **Target Runtime:** PyTorch / ONNX Runtime / TensorRT.

### Load PDDD Pre-trained Model
```python
import torch
from models.model import load_pddd_checkpoint

device = torch.device("cuda:0" if torch.cuda.is_available() else "cpu")
# Direct nn.Module load: torch.load('AlexNet.pth', map_location=device)
# Or state_dict load into 120-class ShuffleNet V2 x0.5:
model = load_pddd_checkpoint("models/shufflenet_v2_x0_5-model-63.pth", num_classes=120, device=device)
```

### PDDD Training, Evaluation, & Batch Prediction
```bash
# Training (fine-tuning)
python models/tarin.py --num_classes 120 --epochs 100 --batch-size 32 --data-path <dataset_dir>

# Single-image / evaluation prediction
python models/predict.py --image <image_path>

# Batch directory prediction
python models/batch_predict.py --data-path <images_dir>
```

### Export to ONNX
```python
from pathlib import Path
from plant_disease_model import export_onnx

export_onnx(Path("plant_shufflenet_v2_x0_5.onnx"))
```

---

## 2. Model 2: Crop Treatment Advisory Model

### Overview
A rule-grounded agronomic advisory model designed to prevent automated chemical misuse and provide safe, regulated treatment recommendations and precise spray tank dosage calculations.

### Features
- **Pathogen Identification:** Categorizes detections into fungal, bacterial, oomycete, virus-vector, trunk, and mite conditions.
- **Candidate Active Ingredients:** Lists vetted chemical options (e.g., mancozeb, copper oxychloride, captan, chlorothalonil, abamectin) aligned with CIBRC (Central Insecticides Board & Registration Committee, India) guidelines.
- **Spray Tank Dosage Calculator:** Calculates exact spray volume and product quantities based on:
  - $\text{Total Water (L)} = \text{Water Rate (L/ha)} \times \text{Field Area (ha)}$
  - $\text{Total Product} = \text{Label Dose per Litre} \times \text{Total Water}$
  - $\text{Dose per Rover Tank} = \text{Label Dose per Litre} \times \text{Tank Volume (16 L)}$
- **Regulatory & Safety Safeguards:** Strict refusal to prescribe arbitrary doses without verified label recommendations; mandatory PPE and weather interlocks.

### Usage Example
```python
from crop_advisory import find_advice, spray_requirement

# 1. Lookup agronomic advice
advice = find_advice("Tomato___Early_blight")
print(advice["action"])
# -> "Remove lower infected leaves; stake plants; protectant fungicide."
print(advice["candidates"])
# -> ['mancozeb', 'chlorothalonil']

# 2. Calculate spray requirements for a 0.5 ha field with a 16 L rover tank
calc = spray_requirement(label_dose_per_litre=2.0, area_ha=0.5, water_l_per_ha=400, tank_l=16, unit='g')
print(calc["product_total"])  # 400.0 g
print(calc["per_tank"])       # 32.0 g in 16 L tank
```

---

## Web Client Integration

Both models are also exposed to the client-side Agrova Farmer web interface via `dist/crop-advisory.js`, enabling real-time advice lookup and tank dose calculations directly on the farmer's mobile device or dashboard without requiring a continuous cloud backend.
