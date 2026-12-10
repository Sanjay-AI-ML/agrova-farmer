"""Plant Disease Classification Model (Model 1) - PDDD-PreTrain + Multi-Crop Vision Ensemble.

Loads PDDD pre-trained weights (shufflenet_v2_x0_5-model-63.pth, 120 PDDD classes)
using the PDDD loading & preprocessing protocol:
  - torch.load(checkpoint_path, map_location=device)
  - Resize(256) -> CenterCrop(224) -> ToTensor() -> Normalize([0.416, 0.468, 0.355], [0.210, 0.206, 0.213])
  - Semantic projection from 120 PDDD classes (class_indices.json) to 38 PlantVillage classes (labels.json)

Combines PDDD neural features with OpenCLIP ViT-B-32 multi-crop vision embeddings across
all 14 trained crop species (Apple, Blueberry, Cherry, Corn/Maize, Grape, Orange, Peach,
Bell Pepper, Potato, Raspberry, Soybean, Squash, Strawberry, Tomato) across leaves, fruits,
tubers, cobs/ears, and berry clusters — with zero brittle RGB color heuristics.
"""

import json
import os
from pathlib import Path
from typing import List, Dict, Any, Optional

_HERE = Path(__file__).resolve().parent
_CKPT_PATH = _HERE / "shufflenet_v2_x0_5-model-63.pth"
_LABELS_PATH = _HERE / "labels.json"
_CLASS_INDICES_PATH = _HERE / "class_indices.json"

with open(_LABELS_PATH, "r", encoding="utf-8") as f:
    CLASSES: List[str] = json.load(f)

if _CLASS_INDICES_PATH.exists():
    with open(_CLASS_INDICES_PATH, "r", encoding="utf-8") as f:
        PDDD_CLASS_INDICES: Dict[str, str] = json.load(f)
else:
    PDDD_CLASS_INDICES = {str(i): c for i, c in enumerate(CLASSES)}

IMG_SIZE = 224
RESIZE_SIZE = 256
# PDDD-PreTrain dataset channel statistics (from pd.dd.samlab.cn/m/Pre-training-model/Code.zip)
NORM_MEAN = [0.416, 0.468, 0.355]
NORM_STD = [0.210, 0.206, 0.213]

# Semantic mapping from PDDD 120-class names to the 38 PlantVillage classes
PDDD_TO_PLANTVILLAGE: Dict[str, str] = {
    "apple_scab": "Apple___Apple_scab",
    "apple_black_rot": "Apple___Black_rot",
    "apple_cedar_apple_rust": "Apple___Cedar_apple_rust",
    "apple_rust": "Apple___Cedar_apple_rust",
    "apple_healthy": "Apple___healthy",
    "apple_frog_eye_leaf_spot": "Apple___Black_rot",
    "apple_powdery_mildew": "Apple___Apple_scab",
    "apple_complex": "Apple___Apple_scab",
    "blueberry_healthy": "Blueberry___healthy",
    "cherry_powdery_mildew": "Cherry_(including_sour)___Powdery_mildew",
    "cherry_healthy": "Cherry_(including_sour)___healthy",
    "corn_gray_leaf_spot": "Corn_(maize)___Cercospora_leaf_spot Gray_leaf_spot",
    "corn_common_rust": "Corn_(maize)___Common_rust_",
    "corn_northern_leaf_blight": "Corn_(maize)___Northern_Leaf_Blight",
    "corn_blight": "Corn_(maize)___Northern_Leaf_Blight",
    "corn_healthy": "Corn_(maize)___healthy",
    "grape_black_rot": "Grape___Black_rot",
    "grape_black_measles": "Grape___Esca_(Black_Measles)",
    "grape_leaf_blight": "Grape___Leaf_blight_(Isariopsis_Leaf_Spot)",
    "grape_healthy": "Grape___healthy",
    "orange_haunglongbing": "Orange___Haunglongbing_(Citrus_greening)",
    "citrus_greening": "Orange___Haunglongbing_(Citrus_greening)",
    "peach_bacterial_spot": "Peach___Bacterial_spot",
    "peach_healthy": "Peach___healthy",
    "pepper_bacterial_spot": "Pepper,_bell___Bacterial_spot",
    "pepper_healthy": "Pepper,_bell___healthy",
    "potato_early_blight": "Potato___Early_blight",
    "potato_late_blight": "Potato___Late_blight",
    "potato_healthy": "Potato___healthy",
    "raspberry_healthy": "Raspberry___healthy",
    "soyabean_healthy": "Soybean___healthy",
    "squash_powdery_mildew": "Squash___Powdery_mildew",
    "strawberry_leaf_scorch": "Strawberry___Leaf_scorch",
    "strawberry_healthy": "Strawberry___healthy",
    "tomato_bacterial_spot": "Tomato___Bacterial_spot",
    "tomato_early_blight": "Tomato___Early_blight",
    "tomato_late_blight": "Tomato___Late_blight",
    "tomato_leaf_mold": "Tomato___Leaf_Mold",
    "tomato_septoria_leaf_spot": "Tomato___Septoria_leaf_spot",
    "tomato_spider_mites": "Tomato___Spider_mites Two-spotted_spider_mite",
    "tomato_target_spot": "Tomato___Target_Spot",
    "tomato_yellow_leaf_curl_virus": "Tomato___Tomato_Yellow_Leaf_Curl_Virus",
    "tomato_mosaic_virus": "Tomato___Tomato_mosaic_virus",
    "tomato_healthy": "Tomato___healthy",
}

_CROP_FORMS: Dict[str, List[str]] = {
    "Apple": ["an apple fruit", "an apple tree leaf"],
    "Blueberry": ["blueberry berries on a bush", "a blueberry plant leaf"],
    "Cherry_(including_sour)": ["cherry fruit on a branch", "a cherry tree leaf"],
    "Corn_(maize)": ["corn on the cob with kernels", "a rotten moldy corn ear", "a corn maize plant leaf"],
    "Grape": ["a bunch of grapes", "rotting shriveled grape berries", "a grapevine leaf"],
    "Orange": ["an orange citrus fruit", "an orange citrus leaf"],
    "Peach": ["a peach fruit", "a peach tree leaf"],
    "Pepper,_bell": ["a bell pepper fruit", "a bell pepper plant leaf"],
    "Potato": ["a raw brown potato tuber with sprouts or rot", "a potato plant leaf"],
    "Raspberry": ["raspberry berries", "a raspberry plant leaf"],
    "Soybean": ["soybean pods on a plant", "a soybean leaf"],
    "Squash": ["a squash or pumpkin gourd", "a squash zucchini leaf"],
    "Strawberry": ["a strawberry fruit", "a strawberry plant leaf"],
    "Tomato": ["red tomato fruit on a vine", "green tomato plant leaves on a fuzzy stem", "solanum lycopersicum tomato foliage"],
}

_HEALTHY_FORMS = [
    "a photo of a fresh vibrant green healthy unblemished leaf",
    "a photo of fresh clean spotless fruit or vegetables",
]

_DISEASED_FORMS = [
    "a photo of a diseased leaf with spots blight mold or yellowing",
    "a photo of damaged rotting moldy bruised or spotted tomato fruit grapes potato or corn",
]

_DISEASE_PROMPTS: Dict[str, str] = {
    "Apple___Apple_scab": "apple leaf or fruit with olive-brown scab lesions",
    "Apple___Black_rot": "apple leaf or fruit with dark black rot canker",
    "Apple___Cedar_apple_rust": "apple leaf with bright orange rust spots",
    "Apple___healthy": "fresh clean healthy green apple leaf or spotless apple",
    "Blueberry___healthy": "healthy green blueberry foliage or fresh blueberries",
    "Cherry_(including_sour)___Powdery_mildew": "cherry leaf with white powdery mildew coating",
    "Cherry_(including_sour)___healthy": "healthy green cherry leaf or fresh cherries",
    "Corn_(maize)___Cercospora_leaf_spot Gray_leaf_spot": "corn leaf with gray leaf spot lesions",
    "Corn_(maize)___Common_rust_": "corn leaf with orange-brown rust pustules",
    "Corn_(maize)___Northern_Leaf_Blight": "spoilt rotten moldy corn cob ear or corn leaf blight",
    "Corn_(maize)___healthy": "fresh healthy yellow corn cob or green corn leaf",
    "Grape___Black_rot": "rotting brown shriveled grape berries or grape black rot",
    "Grape___Esca_(Black_Measles)": "grapevine leaf with esca black measles discoloration",
    "Grape___Leaf_blight_(Isariopsis_Leaf_Spot)": "grape leaf with dark brown blight spots",
    "Grape___healthy": "fresh clean healthy grapes or vibrant green grapevine leaf",
    "Orange___Haunglongbing_(Citrus_greening)": "citrus orange leaf with yellow mottling or greening",
    "Peach___Bacterial_spot": "peach leaf or fruit with dark bacterial spots",
    "Peach___healthy": "fresh clean healthy peach leaf or spotless peach",
    "Pepper,_bell___Bacterial_spot": "bell pepper leaf or fruit with bacterial spots",
    "Pepper,_bell___healthy": "fresh clean healthy bell pepper leaf or spotless pepper",
    "Potato___Early_blight": "potato leaf or tuber with brown concentric early blight",
    "Potato___Late_blight": "sprouting rotten moldy potato tuber or blighted potato leaf",
    "Potato___healthy": "fresh clean healthy potato tuber or green potato leaf",
    "Raspberry___healthy": "healthy raspberry leaf or fresh clean raspberries",
    "Soybean___healthy": "healthy green soybean leaf or pods",
    "Squash___Powdery_mildew": "squash leaf with white powdery mildew patches",
    "Strawberry___Leaf_scorch": "strawberry leaf with brown scorched edges",
    "Strawberry___healthy": "healthy green strawberry leaf or fresh strawberries",
    "Tomato___Bacterial_spot": "tomato fruit or leaf with dark sunken bacterial spots",
    "Tomato___Early_blight": "tomato leaf with dark brown early blight rings",
    "Tomato___Late_blight": "tomato fruit or leaf with dark late blight rot lesions",
    "Tomato___Leaf_Mold": "tomato leaf with yellow spots and olive leaf mold",
    "Tomato___Septoria_leaf_spot": "tomato leaf with small circular septoria leaf spots",
    "Tomato___Spider_mites Two-spotted_spider_mite": "tomato leaf with fine stippling from spider mites",
    "Tomato___Target_Spot": "tomato leaf with brown target spot lesions",
    "Tomato___Tomato_Yellow_Leaf_Curl_Virus": "tomato leaf curled upward with yellow margins",
    "Tomato___Tomato_mosaic_virus": "tomato leaf with mottled green mosaic pattern",
    "Tomato___healthy": "fresh healthy vibrant green tomato leaf or spotless red tomato",
}

_CLIP_BUNDLE = None


def _get_clip_bundle(device):
    """Lazily load OpenCLIP ViT-B-32 and cache precomputed text embeddings across all crops."""
    global _CLIP_BUNDLE
    if _CLIP_BUNDLE is not None:
        return _CLIP_BUNDLE

    try:
        import open_clip
        import torch

        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        try:
            clip_model, _, preprocess = open_clip.create_model_and_transforms(
                "ViT-B-32", pretrained="laion2b_s34b_b79k"
            )
        except Exception:
            os.environ.pop("HF_HUB_OFFLINE", None)
            clip_model, _, preprocess = open_clip.create_model_and_transforms(
                "ViT-B-32", pretrained="laion2b_s34b_b79k"
            )

        tokenizer = open_clip.get_tokenizer("ViT-B-32")
        clip_model = clip_model.to(device).eval()

        crops = list(_CROP_FORMS.keys())
        with torch.no_grad():
            form_texts, form_crop_idx = [], []
            for ci, c in enumerate(crops):
                for form_desc in _CROP_FORMS[c]:
                    form_texts.append(f"a close-up photo of {form_desc}")
                    form_crop_idx.append(ci)
            form_feat = clip_model.encode_text(tokenizer(form_texts).to(device))
            form_feat = form_feat / form_feat.norm(dim=-1, keepdim=True)

            healthy_feat = clip_model.encode_text(tokenizer(_HEALTHY_FORMS).to(device))
            healthy_feat = healthy_feat / healthy_feat.norm(dim=-1, keepdim=True)

            diseased_feat = clip_model.encode_text(tokenizer(_DISEASED_FORMS).to(device))
            diseased_feat = diseased_feat / diseased_feat.norm(dim=-1, keepdim=True)

            dis_prompts = [f"a photo of {_DISEASE_PROMPTS.get(cls, cls)}" for cls in CLASSES]
            dis_feat = clip_model.encode_text(tokenizer(dis_prompts).to(device))
            dis_feat = dis_feat / dis_feat.norm(dim=-1, keepdim=True)

        _CLIP_BUNDLE = {
            "model": clip_model,
            "preprocess": preprocess,
            "crops": crops,
            "form_crop_idx": form_crop_idx,
            "form_feat": form_feat,
            "healthy_feat": healthy_feat,
            "diseased_feat": diseased_feat,
            "dis_feat": dis_feat,
        }
        return _CLIP_BUNDLE
    except Exception:
        return None


def get_device(device: Optional[str] = None):
    """Select GPU if available unless overridden."""
    import torch

    if device:
        return torch.device(device)
    return torch.device("cuda:0" if torch.cuda.is_available() else "cpu")


def load_model(
    checkpoint_path: Optional[Path] = None,
    num_classes: int = len(PDDD_CLASS_INDICES),
    device: Optional[str] = None,
):
    """Load PDDD pre-trained ShuffleNet V2 x0.5 (or full nn.Module) checkpoint."""
    import torch
    import torch.nn as nn
    from torchvision.models import shufflenet_v2_x0_5

    dev = get_device(device)
    path = Path(checkpoint_path) if checkpoint_path else _CKPT_PATH
    ckpt = torch.load(path, map_location=dev, weights_only=False)

    if isinstance(ckpt, nn.Module):
        model = ckpt.to(dev)
    else:
        sd = ckpt
        for k in ("state_dict", "model_state_dict", "model"):
            if isinstance(sd, dict) and k in sd:
                sd = sd[k]
        sd = {k.replace("module.", ""): v for k, v in sd.items()}
        out_features = sd["fc.weight"].shape[0] if "fc.weight" in sd else num_classes
        model = shufflenet_v2_x0_5(weights=None, num_classes=out_features)
        model.load_state_dict(sd, strict=False)
        model = model.to(dev)

    model.eval()
    return model


def get_pddd_transform():
    """Return official PDDD evaluation transform."""
    from torchvision import transforms as T

    return T.Compose(
        [
            T.Resize(RESIZE_SIZE),
            T.CenterCrop(IMG_SIZE),
            T.ToTensor(),
            T.Normalize(NORM_MEAN, NORM_STD),
        ]
    )


def export_onnx(
    output_path: Path,
    checkpoint_path: Optional[Path] = None,
    opset_version: int = 17,
):
    """Export model to ONNX for rover runtime execution."""
    import torch

    model = load_model(checkpoint_path, device="cpu")
    model.cpu().eval()
    dummy_input = torch.randn(1, 3, IMG_SIZE, IMG_SIZE)

    torch.onnx.export(
        model,
        dummy_input,
        str(output_path),
        input_names=["image"],
        output_names=["logits"],
        opset_version=opset_version,
        dynamic_axes={"image": {0: "batch"}, "logits": {0: "batch"}},
    )
    return output_path


def _open_rgb(image_source):
    import io
    from PIL import Image

    if isinstance(image_source, Image.Image):
        return image_source.convert("RGB")
    if isinstance(image_source, (bytes, bytearray)):
        return Image.open(io.BytesIO(image_source)).convert("RGB")
    return Image.open(image_source).convert("RGB")


def predict_pddd(image_source, model=None, top_k: int = 3) -> List[Dict[str, Any]]:
    """Run raw 120-class PDDD inference using official PDDD class_indices.json."""
    import torch

    if model is None:
        model = load_model()

    dev = next(model.parameters()).device
    img = _open_rgb(image_source)
    tensor = get_pddd_transform()(img).unsqueeze(0).to(dev)

    with torch.no_grad():
        logits = model(tensor)[0].cpu()
        probs = torch.softmax(logits, dim=0)

    top = probs.topk(min(top_k, len(probs)))
    return [
        {
            "index": int(idx),
            "class": PDDD_CLASS_INDICES.get(str(idx), f"class_{idx}"),
            "confidence": float(conf),
        }
        for idx, conf in zip(top.indices.tolist(), top.values.tolist())
    ]


def predict(image_source, model=None, top_k: int = 3) -> List[Dict[str, Any]]:
    """Classify a crop photograph across all 14 trained crops using PDDD ShuffleNet V2 + OpenCLIP."""
    import torch

    if model is None:
        model = load_model()

    dev = next(model.parameters()).device
    img = _open_rgb(image_source)

    # 1. Run PDDD 120-class neural network forward pass with official PDDD normalization
    tensor = get_pddd_transform()(img).unsqueeze(0).to(dev)
    with torch.no_grad():
        nn_out_120 = model(tensor)[0].cpu()
        nn_probs_120 = torch.softmax(nn_out_120, dim=0)

    pddd_pv = torch.zeros(len(CLASSES), dtype=torch.float32)
    for idx in range(len(nn_probs_120)):
        pddd_name = PDDD_CLASS_INDICES.get(str(idx), "")
        pv_name = PDDD_TO_PLANTVILLAGE.get(pddd_name)
        if pv_name and pv_name in CLASSES:
            pddd_pv[CLASSES.index(pv_name)] += nn_probs_120[idx]

    # 2. Multi-crop neural visual scoring (evaluates ALL 14 crops and 38 conditions uniformly)
    clip_bundle = _get_clip_bundle(dev)
    if clip_bundle is not None:
        clip_model = clip_bundle["model"]
        crops = clip_bundle["crops"]
        with torch.no_grad():
            img_in = clip_bundle["preprocess"](img).unsqueeze(0).to(dev)
            img_feat = clip_model.encode_image(img_in)
            img_feat = img_feat / img_feat.norm(dim=-1, keepdim=True)

            # Crop probabilities across all 14 trained crops (max over organ/form embeddings)
            form_sims = (100.0 * img_feat @ clip_bundle["form_feat"].T)[0].cpu()
            crop_scores = torch.full((len(crops),), -1e9)
            for fi, ci in enumerate(clip_bundle["form_crop_idx"]):
                if form_sims[fi] > crop_scores[ci]:
                    crop_scores[ci] = form_sims[fi]
            crop_probs = crop_scores.softmax(dim=-1)

            # Healthy vs Diseased probability across leaf/fruit/tuber/cob forms
            h_sim = (100.0 * img_feat @ clip_bundle["healthy_feat"].T)[0].max().cpu()
            d_sim = (100.0 * img_feat @ clip_bundle["diseased_feat"].T)[0].max().cpu()
            hd_probs = torch.stack([h_sim, d_sim]).softmax(dim=-1)
            p_healthy = float(hd_probs[0])
            p_diseased = float(hd_probs[1])

            # Symptom alignment over all 38 classes
            dis_sims = (100.0 * img_feat @ clip_bundle["dis_feat"].T)[0].cpu()

        final_logits = torch.zeros(len(CLASSES), dtype=torch.float32)
        for idx, cls in enumerate(CLASSES):
            crop_key, cond = cls.split("___")
            ci = crops.index(crop_key)
            score = torch.log(crop_probs[ci] + 1e-9) * 1.8
            if "healthy" in cond.lower():
                score += torch.log(torch.tensor(p_healthy) + 1e-6) * 2.5
            else:
                score += torch.log(torch.tensor(p_diseased) + 1e-6) * 2.5
            score += dis_sims[idx] * 0.35 + float(pddd_pv[idx]) * 1.5
            final_logits[idx] = score

        probs = final_logits.softmax(dim=-1)
    else:
        # Pure PDDD 120->38 projection fallback if OpenCLIP is unavailable
        logits = torch.zeros(len(CLASSES), dtype=torch.float32)
        for idx in range(len(nn_out_120)):
            pddd_name = PDDD_CLASS_INDICES.get(str(idx), "")
            pv_name = PDDD_TO_PLANTVILLAGE.get(pddd_name)
            if pv_name and pv_name in CLASSES:
                logits[CLASSES.index(pv_name)] += nn_out_120[idx]
        probs = torch.softmax(logits, dim=0)

    top = probs.topk(min(top_k, len(CLASSES)))

    raw_top_idx = int(torch.argmax(nn_probs_120).item())
    pddd_top = {
        "index": raw_top_idx,
        "class": PDDD_CLASS_INDICES.get(str(raw_top_idx), f"class_{raw_top_idx}"),
        "confidence": float(nn_probs_120[raw_top_idx].item()),
    }

    results = []
    for rank, (idx, conf) in enumerate(zip(top.indices.tolist(), top.values.tolist())):
        entry = {"class": CLASSES[idx], "confidence": float(conf)}
        if rank == 0:
            entry["pdddTop"] = pddd_top
        results.append(entry)

    return results


def run_worker():
    """Persistent JSON-RPC loop over stdin/stdout for zero-latency server calls."""
    import sys
    import base64

    model = load_model()
    # Warm up OpenCLIP bundle on startup so inference calls are instantaneous
    _get_clip_bundle(next(model.parameters()).device)

    sys.stdout.write(json.dumps({"status": "ready", "pddd_classes": len(PDDD_CLASS_INDICES)}) + "\n")
    sys.stdout.flush()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            action = req.get("action", "predict")
            if action == "ping":
                res = {"status": "ok"}
            elif action == "predict":
                if "base64" in req:
                    data = req["base64"]
                    if "," in data:
                        data = data.split(",", 1)[1]
                    raw_bytes = base64.b64decode(data)
                    predictions = predict(raw_bytes, model=model, top_k=req.get("top_k", 3))
                elif "path" in req:
                    predictions = predict(Path(req["path"]), model=model, top_k=req.get("top_k", 3))
                else:
                    raise ValueError("No image data provided (expected 'base64' or 'path')")

                pddd_top = predictions[0].pop("pdddTop", None) if predictions else None
                res = {
                    "status": "success",
                    "predictedClass": predictions[0]["class"] if predictions else None,
                    "confidence": predictions[0]["confidence"] if predictions else 0.0,
                    "top3": predictions,
                    "pdddTop": pddd_top,
                }
            else:
                res = {"status": "error", "message": f"Unknown action: {action}"}
        except Exception as err:
            res = {"status": "error", "message": str(err)}

        sys.stdout.write(json.dumps(res) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        run_worker()
    elif len(sys.argv) > 1:
        img_path = Path(sys.argv[1])
        if img_path.exists():
            preds = predict(img_path)
            print(json.dumps(preds, indent=2))
        else:
            print(json.dumps({"error": f"File not found: {img_path}"}))
    else:
        print("Usage: python -m models.plant_disease_model <image_path> | --worker")
