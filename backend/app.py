from flask import Flask, request, jsonify, send_from_directory, Response
from flask_cors import CORS
import torch
from torchvision import transforms
from PIL import Image
import io
import os
import time
import base64
import numpy as np
import cv2
from werkzeug.utils import secure_filename
from werkzeug.security import check_password_hash, generate_password_hash
import imageio
import struct
import sys
from datetime import datetime
import json as _json2
from queue import Queue
from pymongo import MongoClient, errors
import subprocess
import hashlib
import numpy as np
import chromadb

# Add yolov5 directory to Python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), 'threat/yolov5')))
# Prioritize local models directory over any site-packages 'models'
_MODELS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), 'models'))
if _MODELS_DIR not in sys.path:
    sys.path.insert(0, _MODELS_DIR)

# App
app = Flask(__name__, static_folder="outputs")
CORS(app, 
     origins=["http://localhost:3000", "http://127.0.0.1:3000"],
     methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
     allow_headers=["Content-Type", "Authorization"],
     supports_credentials=True)

MONGO_URI = os.getenv(
    "MONGO_URI",
    "mongodb+srv://snackoverflow8_db_user:V8RmwAvvdFMxy4ig@cluster0.0jiithd.mongodb.net/?appName=Cluster0",
)
mongo_client = None
users_collection = None
# Rover logs collection (merge without breaking existing functionality)
rover_logs_collection = None
# New history collections only
history_detection_collection = None
history_enhancement_collection = None
_trip_event_subscribers = []  # for SSE

def _broadcast_trip_event(event: dict):
    try:
        # Copy to avoid mutation issues
        payload = dict(event)
        for q in list(_trip_event_subscribers):
            try:
                q.put(payload)
            except Exception:
                pass
    except Exception:
        pass

try:
    print("[auth] Connecting to MongoDB...")
    mongo_client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    mongo_client.server_info()
    db = mongo_client["snackover"]
    users_collection = db["users"]
    # Rover logs collection
    try:
        db.create_collection("rover_logs")
    except Exception:
        pass
    rover_logs_collection = db["rover_logs"]
    # New target collections
    # Ensure collections exist; create explicitly if missing
    try:
        db.create_collection("history_detection")
    except Exception:
        pass
    try:
        db.create_collection("history_enhancement")
    except Exception:
        pass
    history_detection_collection = db["history_detection"]
    history_enhancement_collection = db["history_enhancement"]
    
    # Create indexes
    users_collection.create_index("username", unique=True)
    users_collection.create_index("email", unique=True)
    # Rover logs indexes
    try:
        rover_logs_collection.create_index("tripNumber", unique=True)
        rover_logs_collection.create_index("timestamp")
        rover_logs_collection.create_index("username")
    except Exception:
        pass
    for coll in [history_detection_collection, history_enhancement_collection]:
        try:
            coll.create_index("username")
            coll.create_index("timestamp")
        except Exception:
            pass
    
    print("[auth] MongoDB connected successfully!")
except errors.PyMongoError as exc:
    print(f"[auth] Failed to initialize MongoDB: {exc}")
except Exception as exc:
    print(f"[auth] Unexpected error initializing MongoDB: {exc}")

def _users_ready():
    return users_collection is not None

def _bad_request(message):
    return jsonify({"message": message}), 400

@app.route("/signup", methods=["POST"])
def signup():
    if not _users_ready():
        return jsonify({"message": "User service unavailable"}), 503
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    if not username or not email or not password:
        return _bad_request("Username, email, and password are required")
    if users_collection.find_one({"username": username}):
        return jsonify({"message": "Username already taken"}), 409
    if users_collection.find_one({"email": email}):
        return jsonify({"message": "Email already registered"}), 409
    hashed = generate_password_hash(password)
    doc = {
        "username": username,
        "email": email,
        "password": hashed,
        "created_at": datetime.utcnow(),
    }
    try:
        users_collection.insert_one(doc)
    except errors.PyMongoError as exc:
        return jsonify({"message": f"Failed to create user: {exc}"}), 500
    return jsonify({"message": "Signup successful"}), 201

@app.route("/login", methods=["POST"])
def login():
    if not _users_ready():
        return jsonify({"message": "User service unavailable"}), 503
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or data.get("identifier") or data.get("email") or "").strip()
    password = data.get("password") or ""
    if not username or not password:
        return _bad_request("Username and password are required")
    # Allow login by username OR email (case-insensitive for email)
    user = users_collection.find_one({"username": username})
    if not user:
        user = users_collection.find_one({"email": username.lower()})
    if not user:
        return jsonify({"message": "User not found. Please sign up."}), 404
    if not check_password_hash(user.get("password", ""), password):
        return jsonify({"message": "Invalid credentials"}), 401
    return jsonify({
        "message": "Login successful",
        "user": {"username": user["username"], "email": user.get("email")},
    })

@app.route("/profile/<username>", methods=["GET"])
def get_profile(username):
    if not _users_ready():
        return jsonify({"message": "User service unavailable"}), 503
    user = users_collection.find_one({"username": username})
    if not user:
        return jsonify({"message": "User not found"}), 404
    return jsonify({
        "username": user["username"],
        "email": user.get("email", ""),
    })

@app.route("/profile/<username>", methods=["PUT"])
def update_profile(username):
    if not _users_ready():
        return jsonify({"message": "User service unavailable"}), 503
    data = request.get_json(silent=True) or {}
    new_email = (data.get("email") or "").strip().lower()
    if not new_email:
        return _bad_request("Email is required")
    user = users_collection.find_one({"username": username})
    if not user:
        return jsonify({"message": "User not found"}), 404
    # Check if new email is already used by another user
    existing = users_collection.find_one({"email": new_email, "username": {"$ne": username}})
    if existing:
        return jsonify({"message": "Email already in use"}), 409
    try:
        users_collection.update_one(
            {"username": username},
            {"$set": {"email": new_email}}
        )
    except errors.PyMongoError as exc:
        return jsonify({"message": f"Failed to update profile: {exc}"}), 500
    return jsonify({"message": "Profile updated successfully"})

# ======== Health Endpoint ========
@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})

@app.route("/change-password", methods=["POST"])
def change_password():
    if not _users_ready():
        return jsonify({"message": "User service unavailable"}), 503
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or data.get("identifier") or "").strip()
    email_in = (data.get("email") or "").strip().lower()
    old_password = data.get("oldPassword") or data.get("old_password") or ""
    new_password = data.get("newPassword") or data.get("new_password") or ""

    if (not username and not email_in) or not old_password or not new_password:
        return jsonify({"message": "username or email, oldPassword and newPassword are required"}), 400
    if old_password == new_password:
        return jsonify({"message": "New password must be different from old password"}), 400

    user = None
    if username:
        user = users_collection.find_one({"username": username})
    if not user and email_in:
        user = users_collection.find_one({"email": email_in})
    if not user:
        return jsonify({"message": "User not found"}), 404
    if not check_password_hash(user.get("password", ""), old_password):
        return jsonify({"message": "Old password is incorrect"}), 401

    try:
        hashed = generate_password_hash(new_password)
        users_collection.update_one({"username": user["username"]}, {"$set": {"password": hashed}})
        return jsonify({"message": "Password changed successfully"})
    except errors.PyMongoError as exc:
        return jsonify({"message": f"Failed to change password: {exc}"}), 500

# ======== History/Logs Endpoints ========
@app.route("/history/detection/<username>", methods=["GET"])
def get_detection_history(username):
    if not _users_ready():
        return jsonify({"message": "User service unavailable"}), 503
    try:
        # Get query parameters for pagination
        limit = int(request.args.get('limit', 50))
        skip = int(request.args.get('skip', 0))
        
        # Fetch detection logs for the user, sorted by most recent
        logs = list(history_detection_collection.find({"username": username}).sort("timestamp", -1).skip(skip).limit(limit))
        
        # Convert ObjectId to string for JSON serialization
        for log in logs:
            log['_id'] = str(log['_id'])
            
        return jsonify({
            "username": username,
            "logs": logs,
            "count": len(logs)
        })
    except Exception as exc:
        return jsonify({"message": f"Failed to fetch detection history: {exc}"}), 500

@app.route("/history/enhancement/<username>", methods=["GET"])
def get_enhancement_history(username):
    if not _users_ready():
        return jsonify({"message": "User service unavailable"}), 503
    try:
        # Get query parameters for pagination
        limit = int(request.args.get('limit', 50))
        skip = int(request.args.get('skip', 0))
        
        # Fetch ONLY pure enhancement logs (exclude detection operations)
        # Only show: image_enhancement, video_enhancement
        # Exclude: enhance_then_detect, enhance_detect_video, enhance_detect, enhance_video (old naming)
        logs = list(history_enhancement_collection.find({
            "username": username,
            "operation_type": {"$in": ["image_enhancement", "video_enhancement"]}
        }).sort("timestamp", -1).skip(skip).limit(limit))
        
        # Convert ObjectId to string for JSON serialization
        for log in logs:
            log['_id'] = str(log['_id'])
            
        return jsonify({
            "username": username,
            "logs": logs,
            "count": len(logs)
        })
    except Exception as exc:
        return jsonify({"message": f"Failed to fetch enhancement history: {exc}"}), 500

# Endpoint to add history logs dynamically
@app.route('/history/add', methods=['POST'])
def add_history():
    try:
        data = request.json
        username = data.get('username')
        log_type = data.get('type')  # 'enhancement' or 'detection'
        log_data = data.get('data')

        if not username or not log_type or not log_data:
            return jsonify({"message": "Invalid request data"}), 400

        # Route to the correct new collections
        if log_type == 'enhancement':
            collection = history_enhancement_collection
        elif log_type == 'detection':
            collection = history_detection_collection
        else:
            return jsonify({"message": "Unsupported log type"}), 400

        if collection is None:
            return jsonify({"message": "History service unavailable"}), 503

        collection.insert_one({
            "username": username,
            "data": log_data,
            "timestamp": datetime.utcnow()
        })

        return jsonify({"message": "Log added successfully"}), 201
    except Exception as e:
        print("Error adding history log:", e)
        return jsonify({"message": "Failed to add log"}), 500

# NOTE: Duplicate simple history endpoints removed to avoid route conflicts.
# Use the existing paginated GET endpoints defined earlier for enhancement and detection history.

# Helper function to log detection activity
def log_detection(username, image_name, detections, confidence_scores, annotated_path=None, detection_count=None):
    if history_detection_collection is None:
        return
    try:
        # Store detections exactly as parsed from YOLO to match annotated image
        if not detections:
            detections = ["no_threats"]
        doc = {
            "username": username,
            "image_name": image_name,
            "detections": detections,
            "confidence_scores": confidence_scores,
            "timestamp": datetime.utcnow()
        }
        if annotated_path:
            doc["annotated_path"] = annotated_path
        if detection_count is not None:
            doc["detection_count"] = detection_count
        history_detection_collection.insert_one(doc)
    except Exception as exc:
        print(f"Failed to log detection: {exc}")

# Helper function to log enhancement activity
def log_enhancement(username, image_name, operation_type, metrics=None):
    if history_enhancement_collection is None:
        return
    try:
        history_enhancement_collection.insert_one({
            "username": username,
            "image_name": image_name,
            "operation_type": operation_type,
            "metrics": metrics or {},
            "timestamp": datetime.utcnow()
        })
    except Exception as exc:
        print(f"Failed to log enhancement: {exc}")

# ======== RAG / Chatbot Helpers ========
_RAG_DB_PATH = os.path.join(os.path.dirname(__file__), 'rag-chatbot', 'chroma_db')
_RAG_COLLECTION = 'jalnetra_docs'

def _simple_hash_embed(texts):
    """Local deterministic embedding compatible with index builder."""
    vectors = []
    for t in texts:
        h = hashlib.sha256(t.encode("utf-8")).hexdigest()
        ints = [int(h[i:i+4], 16) for i in range(0, 64, 4)]
        vec = np.array(ints, dtype=float)
        norm = np.linalg.norm(vec) or 1.0
        vec = vec / norm
        vectors.append(vec.tolist())
    return vectors

def _build_prompt(question, retrieved_docs, context_data=None):
    system = (
        "You are JalNetraBot. "
        "Answer ONLY questions about the Jal Netra underwater enhancement project. "
        "If the user asks something outside this domain, politely refuse."
    )
    ctx_parts = []
    if retrieved_docs:
        ctx_parts.append("Retrieved Documents:\n" + "\n\n".join(retrieved_docs))
    if context_data:
        # Merge page-to-chat data (metrics, enhancement, detection results)
        try:
            import json as _json
            ctx_parts.append("Page Context:\n" + _json.dumps(context_data, ensure_ascii=False, indent=2))
        except Exception:
            ctx_parts.append(f"Page Context:\n{context_data}")
    context = "\n\n".join(ctx_parts) if ctx_parts else "(no retrieved context)"
    prompt = (
        f"SYSTEM:\n{system}\n\n"
        f"CONTEXT:\n{context}\n\n"
        f"QUESTION:\n{question}\n\n"
        f"ANSWER:\n"
    )
    return prompt

def _run_qwen_ollama(prompt, timeout=60):
    try:
        proc = subprocess.run(
            ["ollama", "run", "qwen2.5:7b"],
            input=prompt.encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout
        )
        out = proc.stdout.decode("utf-8", errors="ignore").strip()
        err = proc.stderr.decode("utf-8", errors="ignore").strip()
        if not out:
            return None, err
        return out, err
    except subprocess.TimeoutExpired:
        return None, "Ollama Qwen timeout"
    except FileNotFoundError:
        # Ollama not installed or not in PATH
        return None, "Ollama not available"
    except Exception as exc:
        return None, f"Ollama error: {exc}"

def _fallback_answer():
    return "I can only answer questions related to the Jal Netra underwater enhancement project."

@app.route("/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}
    question = (data.get("question") or "").strip()
    context_data = data.get("contextData")
    if not question:
        return jsonify({"answer": "Please provide a question."}), 400

    # Connect to ChromaDB
    retrieved_docs = []
    try:
        client = chromadb.PersistentClient(path=_RAG_DB_PATH)
        collection = client.get_collection(_RAG_COLLECTION)
        q_emb = _simple_hash_embed([question])
        res = collection.query(query_embeddings=q_emb, n_results=4)
        # res['documents'] is a list of lists (per query)
        docs = res.get('documents') or []
        if docs and isinstance(docs[0], list):
            retrieved_docs = docs[0]
    except Exception as exc:
        # ChromaDB unavailable or empty; continue with empty context
        print(f"[chat] Retrieval error: {exc}")

    prompt = _build_prompt(question, retrieved_docs, context_data)
    answer, err = _run_qwen_ollama(prompt, timeout=60)

    if not answer:
        return jsonify({"answer": _fallback_answer()}), 200

    # Domain guardrail: relax if we have any context (retrieved docs or contextData)
    # Only enforce strict refusal when there's no context to anchor the answer.
    if not retrieved_docs and not context_data:
        lower = answer.lower()
        keywords = ["jal netra", "underwater", "enhancement", "pipeline", "metrics", "detection"]
        if not any(k in lower for k in keywords):
            return jsonify({"answer": _fallback_answer()}), 200

    return jsonify({"answer": answer}), 200

# ======== Rover Logs APIs (merged) ========
def _mongo_ready():
    return rover_logs_collection is not None

@app.route("/api/rover-trips", methods=["GET"])
def get_rover_trips_api():
    if not _mongo_ready():
        return jsonify({"message": "Rover trips service unavailable"}), 503
    try:
        trips_cursor = rover_logs_collection.find()
        trips = []
        for trip in trips_cursor:
            doc = {k: v for k, v in trip.items() if k != "_id"}
            # Ensure baseline fields exist
            doc.setdefault("tripNumber", None)
            doc.setdefault("threatDetected", False)
            # Derive threatsDetected if not present
            if "threatsDetected" not in doc:
                if isinstance(doc.get("threatDetails"), list):
                    doc["threatsDetected"] = len(doc["threatDetails"]) or (1 if doc.get("threatDetected") else 0)
                else:
                    doc["threatsDetected"] = 1 if doc.get("threatDetected") else 0
            trips.append(doc)
        return jsonify(trips)
    except Exception as exc:
        return jsonify({"message": f"Failed to fetch rover trips: {exc}"}), 500

@app.route("/api/rover-trips", methods=["POST"])
def log_rover_trip_api():
    if not _mongo_ready():
        return jsonify({"message": "Rover trips service unavailable"}), 503
    try:
        # Be tolerant of client JSON formatting/headers
        data = request.get_json(silent=True) or {}
        # Validate minimal schema
        trip_num = data.get("tripNumber")
        threat_details_in = data.get("threatDetails")
        start_time = data.get("startTime")
        video_duration = data.get("videoDuration")
        if not trip_num:
            return jsonify({"message": "tripNumber is required"}), 400
        if threat_details_in is None or not isinstance(threat_details_in, list):
            return jsonify({"message": "threatDetails (array) is required"}), 400
        if start_time is None:
            return jsonify({"message": "startTime is required (ISO string)"}), 400
        if video_duration is None:
            return jsonify({"message": "videoDuration is required (string)"}), 400
        # Minimal fields support + compatibility extras
        threat_details = threat_details_in
        threat_detected = data.get("threatDetected")
        if threat_detected is None:
            threat_detected = True if threat_details else False
        trip = {
            "tripNumber": trip_num,
            "tripName": data.get("tripName"),
            "threatDetected": threat_detected,
            "threatDetails": threat_details,
            "threatImage": data.get("threatImage"),
            "startTime": start_time,
            "videoDuration": video_duration,
            "timestamp": datetime.utcnow()
        }
        rover_logs_collection.insert_one(trip)
        try:
            # Broadcast SSE event for live notifications
            _broadcast_trip_event({
                "tripNumber": trip.get("tripNumber"),
                "tripName": trip.get("tripName"),
                "threatDetails": trip.get("threatDetails", []),
                "startTime": trip.get("startTime"),
                "videoDuration": trip.get("videoDuration"),
                "timestamp": trip.get("timestamp").isoformat() if isinstance(trip.get("timestamp"), datetime) else trip.get("timestamp"),
            })
        except Exception:
            pass
        return jsonify({"message": "Trip logged"}), 201
    except errors.DuplicateKeyError:
        return jsonify({"message": "Trip with this tripNumber already exists"}), 409
    except Exception as exc:
        return jsonify({"message": f"Failed to log rover trip: {exc}"}), 500

# Get details for a single rover trip by tripNumber
@app.route("/api/rover-trips/<tripNumber>", methods=["GET"])
def get_rover_trip_details(tripNumber):
    if not _mongo_ready():
        return jsonify({"message": "Rover trips service unavailable"}), 503
    try:
        doc = rover_logs_collection.find_one({"tripNumber": tripNumber})
        if not doc:
            return jsonify({"message": "Trip not found"}), 404
        # Convert _id
        doc.pop("_id", None)
        return jsonify(doc)
    except Exception as exc:
        return jsonify({"message": f"Failed to fetch trip: {exc}"}), 500

@app.route("/api/trips", methods=["GET"])
def get_trips():
    if rover_logs_collection is None:
        return jsonify({"message": "Trips service unavailable"}), 503
    try:
        trips_cursor = rover_logs_collection.find()
        trips = []
        for trip in trips_cursor:
            trips.append({
                "tripNumber": trip.get("tripNumber"),
                "threatImage": trip.get("threatImage"),
                "startTime": trip.get("startTime"),
                "videoDuration": trip.get("videoDuration"),
            })
        return jsonify(trips)
    except Exception as exc:
        return jsonify({"message": f"Failed to fetch trips: {exc}"}), 500

# Server-Sent Events stream for new rover trips (use a non-conflicting path)
@app.route("/api/rover-trips/events", methods=["GET"])
def rover_trips_stream():
    if not _mongo_ready():
        return jsonify({"message": "Rover trips service unavailable"}), 503
    def gen():
        q = Queue()
        _trip_event_subscribers.append(q)
        try:
            # Send a comment to keep connection alive initially
            yield ": connected\n\n"
            while True:
                event = q.get()
                try:
                    data = _json2.dumps(event, ensure_ascii=False)
                except Exception:
                    continue
                yield f"data: {data}\n\n"
        except GeneratorExit:
            pass
        finally:
            try:
                _trip_event_subscribers.remove(q)
            except ValueError:
                pass
    headers = {
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",
    }
    return Response(gen(), mimetype="text/event-stream", headers=headers)

# ========= 1. LOAD MODEL ONCE ==========
channels = 3
# Match training defaults from your script
num_blocks = 30
num_down = 2
use_att_up = False
use_att_down = True
img_height = 256
img_width = 256

# Removed RAUNE-Net import; using FUNIEGAN instead
# Threat detection (YOLOv5 wrapper)
try:
    from threat.inference import UnderwaterDetector
except Exception:
    UnderwaterDetector = None

# ======== YOLO Class Names Mapping ========
# Prefer reading names directly from the active YOLO weights to avoid mismatches.
def _load_yolo_names_from_weights():
    try:
        # Import DetectMultiBackend from local yolov5 repo (path already added above)
        from models.common import DetectMultiBackend
        weights_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'threat', 'weights', 'best.pt')
        if not os.path.exists(weights_path):
            return None
        # Create backend in CPU to only read metadata
        backend = DetectMultiBackend(weights_path, device='cpu', dnn=False, data=None, fp16=False)
        names = backend.names
        if isinstance(names, (list, tuple)) and len(names) > 0:
            return list(names)
        # Some weights may store names as dict {idx: name}
        if isinstance(names, dict) and names:
            return [names[i] for i in sorted(names.keys())]
    except Exception as _e:
        print(f"Warning: failed to load YOLO names from weights: {_e}")
        return None

# Fallback to a static list only if dynamic loading fails
YOLO_NAMES = _load_yolo_names_from_weights() or [
    'diver',
    'mine',
    'submarine',
]

# Debug endpoint to inspect current YOLO names used by backend
@app.route('/debug/yolo-names', methods=['GET'])
def debug_yolo_names():
    names = _load_yolo_names_from_weights() or YOLO_NAMES
    return jsonify({"yolo_names": names, "count": len(names)})

# Try to instantiate model to match saved weights strictly
def _build_model_matching_weights():
    """Initialize FUNIEGAN generator with provided weights, replacing RAUNE-Net."""
    import importlib.util
    backend_dir = os.path.dirname(os.path.abspath(__file__))
    # Resolve funiegan module directly from file to avoid 'models' name conflicts
    funie_path = os.path.join(backend_dir, 'models', 'funiegan.py')
    if not os.path.exists(funie_path):
        raise FileNotFoundError(f"FUNIEGAN module not found at {funie_path}")
    spec = importlib.util.spec_from_file_location('funiegan_module', funie_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(mod)
    GeneratorFunieGAN = getattr(mod, 'GeneratorFunieGAN')

    candidate_paths = [
        os.path.join(backend_dir, 'weights', 'generator_95.pth'),
        os.path.join(os.path.dirname(backend_dir), 'weights', 'generator_95.pth'),
    ]
    weights_path = next((p for p in candidate_paths if os.path.exists(p)), None)
    if not weights_path:
        raise FileNotFoundError(f"FUNIEGAN weights not found. Tried: {candidate_paths}")
    m = GeneratorFunieGAN()
    state = torch.load(weights_path, map_location='cpu')
    m.load_state_dict(state)
    print("Loaded FUNIEGAN generator weights")
    return m

model = _build_model_matching_weights()
model.eval()
transform = transforms.Compose([
    transforms.Resize((256, 256), transforms.InterpolationMode.BICUBIC),
    transforms.ToTensor(),
    transforms.Normalize((0.5, 0.5, 0.5), (0.5, 0.5, 0.5)),
])

# Initialize detector if available
detector = None
def _get_detector():
    global detector
    if detector is not None:
        return detector
    if UnderwaterDetector is None:
        return None
    weights_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'threat', 'weights', 'best.pt')
    if not os.path.exists(weights_path):
        print(f"Warning: detector weights not found at {weights_path}")
        return None
    try:
        # Ensure working directory friendly to torch.hub (internet may be required on first run)
        detector = UnderwaterDetector(weights_path=weights_path, conf_threshold=0.25, iou_threshold=0.45)
        return detector
    except Exception as e:
        print(f"Warning: failed to initialize UnderwaterDetector: {e}")
        return None

# ========= 2. FILE PROCESSING FUNCTIONS ==========
def is_sonar_file(filename):
    """Check if file is a supported sonar format"""
    sonar_extensions = ['.xtf', '.sdf', '.s7k', '.raw', '.kcd']
    return any(filename.lower().endswith(ext) for ext in sonar_extensions)

def is_video_file(filename):
    """Check if file is a supported video format"""
    video_extensions = ['.mp4', '.avi', '.mov', '.mkv', '.wmv', '.flv', '.webm']
    return any(filename.lower().endswith(ext) for ext in video_extensions)

def is_image_file(filename):
    """Check if file is a supported image format"""
    image_extensions = ['.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif', '.gif']
    return any(filename.lower().endswith(ext) for ext in image_extensions)

def process_sonar_file(file_path, file_extension):
    """Process sonar files and convert to image format"""
    try:
        if file_extension in ['.xtf', '.sdf', '.s7k', '.raw', '.kcd']:
            # For now, we'll create a placeholder processing
            # In a real implementation, you'd use specific sonar processing libraries
            # like pyxtf for .xtf files or custom parsers for other formats
            
            # Create a mock sonar image visualization
            sonar_img = np.random.randint(0, 255, (256, 256, 3), dtype=np.uint8)
            # Add some structure to make it look like sonar data
            for i in range(0, 256, 32):
                cv2.line(sonar_img, (i, 0), (i, 256), (100, 100, 100), 1)
            for j in range(0, 256, 32):
                cv2.line(sonar_img, (0, j), (256, j), (100, 100, 100), 1)
            
            return Image.fromarray(sonar_img)
    except Exception as e:
        print(f"Error processing sonar file: {e}")
        # Return a default error image
        error_img = np.zeros((256, 256, 3), dtype=np.uint8)
        cv2.putText(error_img, 'Sonar Processing', (50, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        cv2.putText(error_img, 'Error', (100, 150), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        return Image.fromarray(error_img)

def extract_video_frame(file_path, frame_number=0):
    """Extract a frame from video for processing"""
    try:
        cap = cv2.VideoCapture(file_path)
        if frame_number > 0:
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_number)
        ret, frame = cap.read()
        cap.release()
        if ret:
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            return Image.fromarray(frame_rgb)
        else:
            # Return default frame if extraction fails
            default_frame = np.zeros((256, 256, 3), dtype=np.uint8)
            cv2.putText(default_frame, 'Video Frame', (70, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            cv2.putText(default_frame, 'Extraction Error', (40, 150), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)
            return Image.fromarray(default_frame)
    except Exception as e:
        print(f"Error extracting video frame: {e}")
        error_frame = np.zeros((256, 256, 3), dtype=np.uint8)
        cv2.putText(error_frame, 'Video Error', (70, 128), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        return Image.fromarray(error_frame)

# ========= 3. PREPROCESSING ==========
transform = transforms.Compose([
    transforms.Resize((img_height, img_width), transforms.InterpolationMode.BICUBIC),
    transforms.ToTensor(),
    transforms.Normalize((0.5, 0.5, 0.5), (0.5, 0.5, 0.5)),
])

# ========= Metrics Helpers: UCIQE and NIQE =========
# Best-effort imports for NIQE backends
try:
    from skimage import __version__ as _skimage_ver
except Exception:
    _skimage_ver = None
try:
    from skimage.metrics import niqe as _skimage_niqe
    _HAS_SKIMAGE_NIQE = True
except Exception as e:
    print(f"[metrics] skimage NIQE import failed: {e}")
    _HAS_SKIMAGE_NIQE = False

try:
    import pyiqa as _pyiqa
    _HAS_PYIQA = True
except Exception as e:
    print(f"[metrics] pyiqa import failed: {e}")
    _HAS_PYIQA = False

print(f"[metrics] NIQE availability -> skimage: {_HAS_SKIMAGE_NIQE} (ver={_skimage_ver}), pyiqa: {_HAS_PYIQA}")

def compute_uciqe(rgb_np):
    """Compute UCIQE on an RGB uint8 numpy image. Returns float or None on failure.
    UCIQE = 0.4680*std(chroma) + 0.2745*con_l + 0.2576*mean(saturation)
    """
    try:
        if not isinstance(rgb_np, np.ndarray) or rgb_np.ndim != 3 or rgb_np.shape[2] != 3:
            return None
        # LAB via OpenCV preferred
        if cv2 is not None:
            lab = cv2.cvtColor(rgb_np, cv2.COLOR_RGB2LAB).astype(np.float32)
            L = lab[..., 0] * (100.0 / 255.0)
            a = lab[..., 1] - 128.0
            b = lab[..., 2] - 128.0
        else:
            # Pillow fallback
            arr = np.asarray(Image.fromarray(rgb_np, 'RGB').convert('LAB')).astype(np.float32)
            L = arr[..., 0] * (100.0 / 255.0)
            a = arr[..., 1] - 128.0
            b = arr[..., 2] - 128.0
        chroma = np.sqrt(a * a + b * b)
        std_c = float(np.std(chroma))
        # L contrast between 1st and 99th percentiles
        p1 = float(np.percentile(L, 1))
        p99 = float(np.percentile(L, 99))
        con_l = p99 - p1
        # Mean saturation from HSV
        if cv2 is not None:
            hsv = cv2.cvtColor(rgb_np, cv2.COLOR_RGB2HSV).astype(np.float32)
            S = hsv[..., 1] / 255.0
        else:
            arr_hsv = np.asarray(Image.fromarray(rgb_np, 'RGB').convert('HSV')).astype(np.float32)
            S = arr_hsv[..., 1] / 255.0
        mu_s = float(np.mean(S))
        return 0.4680 * std_c + 0.2745 * con_l + 0.2576 * mu_s
    except Exception:
        return None

_pyiqa_metric_cache = None
def compute_niqe(rgb_np):
    """Compute NIQE on an RGB uint8 numpy image. Returns float or None on failure.
    Prefers scikit-image's NIQE; falls back to pyiqa if available.
    Lower is better.
    """
    try:
        if not isinstance(rgb_np, np.ndarray):
            return None
        # Convert to grayscale float32 [0,1]
        if rgb_np.ndim == 3 and rgb_np.shape[2] == 3:
            if cv2 is not None:
                gray = cv2.cvtColor(rgb_np, cv2.COLOR_RGB2GRAY)
            else:
                gray = np.dot(rgb_np[..., :3], [0.299, 0.587, 0.114]).astype(np.uint8)
        else:
            gray = rgb_np
        gray = gray.astype(np.float32) / 255.0

        # Ensure reasonable size for NIQE computation (skimage requires sufficient texture)
        try:
            gh, gw = gray.shape[:2]
            min_side = 96
            if gh < min_side or gw < min_side:
                scale = max(min_side/gh, min_side/gw)
                new_w = int(round(gw*scale))
                new_h = int(round(gh*scale))
                gray = cv2.resize(gray, (new_w, new_h), interpolation=cv2.INTER_CUBIC)
        except Exception:
            pass

        if _HAS_SKIMAGE_NIQE:
            val = _skimage_niqe(gray)
            try:
                v = float(val)
                if not np.isfinite(v):
                    return None
                return v
            except Exception:
                return None
        if _HAS_PYIQA:
            import torch as _torch
            global _pyiqa_metric_cache
            if _pyiqa_metric_cache is None:
                _pyiqa_metric_cache = _pyiqa.create_metric('niqe', device='cpu')
            img = _torch.from_numpy(rgb_np).permute(2, 0, 1).float() / 255.0
            img = img.unsqueeze(0)
            val = _pyiqa_metric_cache(img)
            try:
                v = float(val.item())
                if not np.isfinite(v):
                    return None
                return v
            except Exception:
                return None
        # No true NIQE backend available; return None so UI omits NIQE
        return None
    except Exception:
        return None

# ========= 4. INFERENCE API ==========
@app.route("/enhance", methods=["POST"])
def enhance_image():
    if "image" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    file = request.files["image"]
    filename = secure_filename(file.filename) if file.filename else "unknown"
    username = request.form.get("username", "anonymous")  # Get username from form data
    
    # Save uploaded file temporarily for processing
    temp_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "temp")
    os.makedirs(temp_dir, exist_ok=True)
    temp_path = os.path.join(temp_dir, filename)
    file.save(temp_path)
    
    try:
        # Determine file type and process accordingly
        if is_image_file(filename):
            img = Image.open(temp_path).convert("RGB")
        elif is_video_file(filename):
            frame_number = int(request.form.get("frame_number", 0))
            img = extract_video_frame(temp_path, frame_number)
        elif is_sonar_file(filename):
            file_extension = os.path.splitext(filename)[1].lower()
            img = process_sonar_file(temp_path, file_extension)
        else:
            return jsonify({"error": f"Unsupported file format: {filename}"}), 400
    except Exception as e:
        return jsonify({"error": f"Error processing file: {str(e)}"}), 400
    finally:
        # Clean up temporary file
        if os.path.exists(temp_path):
            os.remove(temp_path)

    # Preprocess
    img_tensor = transform(img).unsqueeze(0)

    # Optional passthrough to validate pipeline (set form field passthrough=true)
    passthrough = request.form.get("passthrough", "false").lower() == "true"
    # Inference
    with torch.no_grad():
        output = img_tensor if passthrough else model(img_tensor)

    # De-normalize to [0,1]
    input_t = img_tensor.squeeze(0)
    output = output.squeeze(0)
    # De-normalize both input and output from [-1,1] to [0,1]
    input_t = (input_t * 0.5) + 0.5
    input_t = input_t.clamp(0, 1)
    output = (output * 0.5) + 0.5
    output = output.clamp(0, 1)

    # To PNG base64
    out_img = transforms.ToPILImage()(output)
    img_bytes = io.BytesIO()
    out_img.save(img_bytes, format="PNG")
    img_bytes.seek(0)
    b64_image = base64.b64encode(img_bytes.read()).decode("utf-8")

    # Metrics: PSNR, SSIM (per-channel avg), UQI-like
    import torch as _torch

    def _psnr(a, b, max_val=1.0):
        mse = _torch.mean((a - b) ** 2)
        if mse.item() == 0:
            return 100.0
        return (20 * _torch.log10(_torch.tensor(max_val)) - 10 * _torch.log10(mse)).item()

    def _ssim(a, b):
        # a,b shape: CxHxW in [0,1]; compute per-channel SSIM
        C1 = 0.01 ** 2
        C2 = 0.03 ** 2
        vals = []
        for c in range(a.shape[0]):
            ax = a[c]
            bx = b[c]
            mu_x = _torch.mean(ax)
            mu_y = _torch.mean(bx)
            sigma_x = _torch.var(ax)
            sigma_y = _torch.var(bx)
            sigma_xy = _torch.mean((ax - mu_x) * (bx - mu_y))
            num = (2 * mu_x * mu_y + C1) * (2 * sigma_xy + C2)
            den = (mu_x ** 2 + mu_y ** 2 + C1) * (sigma_x + sigma_y + C2)
            ssim_c = (num / (den + 1e-12)).clamp(0, 1)
            vals.append(ssim_c)
        return _torch.stack(vals).mean().item()

    def _uqi(a, b):
        # Simple Universal Image Quality Index (Wang et al.) per-channel average
        vals = []
        for c in range(a.shape[0]):
            ax = a[c].flatten()
            bx = b[c].flatten()
            mu_x = _torch.mean(ax)
            mu_y = _torch.mean(bx)
            sigma_x = _torch.var(ax)
            sigma_y = _torch.var(bx)
            cov_xy = _torch.mean((ax - mu_x) * (bx - mu_y))
            num = 4 * mu_x * mu_y * cov_xy
            den = (mu_x ** 2 + mu_y ** 2) * (sigma_x + sigma_y)
            uqi_c = (num / (den + 1e-12)).clamp(-1, 1)
            vals.append(uqi_c)
        return _torch.stack(vals).mean().item()

    psnr_val = _psnr(output, input_t)
    ssim_val = _ssim(output, input_t)
    uqi_val = _uqi(output, input_t)

    # Additional no-reference metrics on enhanced image
    try:
        enhanced_np = np.array(out_img.convert('RGB'))
    except Exception:
        enhanced_np = None
    uciqe_val = compute_uciqe(enhanced_np) if enhanced_np is not None else None
    niqe_val = compute_niqe(enhanced_np) if enhanced_np is not None else None

    # Save enhanced image to backend/outputs with timestamp (absolute path)
    backend_dir = os.path.dirname(os.path.abspath(__file__))
    outputs_dir = os.path.join(backend_dir, "outputs")
    os.makedirs(outputs_dir, exist_ok=True)
    ts = time.strftime("%Y%m%d-%H%M%S")
    filename = f"enhanced_{ts}.png"
    file_path = os.path.join(outputs_dir, filename)
    try:
        out_img.save(file_path, format="PNG")
        print(f"Saved enhanced image: {file_path}")
    except Exception as e:
        print(f"Failed to save enhanced image to {file_path}: {e}")

    # Log enhancement activity
    log_enhancement(
        username=username,
        image_name=filename,
        operation_type="image_enhancement",
        metrics={
            "psnr": round(psnr_val, 3),
            "ssim": round(ssim_val, 3),
            "uqi": round(uqi_val, 3),
            "uciqe": (round(float(uciqe_val), 3) if isinstance(uciqe_val, (int, float)) else None),
            "niqe": (round(float(niqe_val), 3) if isinstance(niqe_val, (int, float)) else None),
        }
    )

    return jsonify({
        "image": f"data:image/png;base64,{b64_image}",
        "metrics": {
            "psnr": round(psnr_val, 3),
            "ssim": round(ssim_val, 3),
            "uqi": round(uqi_val, 3),
            "uciqe": (round(float(uciqe_val), 3) if isinstance(uciqe_val, (int, float)) else None),
            "niqe": (round(float(niqe_val), 3) if isinstance(niqe_val, (int, float)) else None),
        },
        "file": file_path,
        "file_exists": os.path.exists(file_path)
    })

@app.route("/generate_report", methods=["POST"])
def generate_report():
    """Generate a PDF report with original and enhanced images with quality metrics"""
    from reportlab.lib.pagesizes import letter, A4
    from reportlab.lib.units import inch
    from reportlab.pdfgen import canvas
    from reportlab.lib.utils import ImageReader
    import io
    
    try:
        data = request.get_json()
        original_image_data = data.get("originalImage")
        enhanced_image_data = data.get("enhancedImage")
        metrics = data.get("metrics", {})
        
        if not original_image_data or not enhanced_image_data:
            return jsonify({"error": "Missing image data"}), 400
        
        # Create PDF in memory
        pdf_buffer = io.BytesIO()
        c = canvas.Canvas(pdf_buffer, pagesize=letter)
        width, height = letter
        
        # Title
        c.setFont("Helvetica-Bold", 24)
        c.drawString(1*inch, height - 1*inch, "Image Enhancement Report")
        
        # Timestamp
        c.setFont("Helvetica", 10)
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        c.drawString(1*inch, height - 1.3*inch, f"Generated on: {timestamp}")
        
        # Convert base64 images to PIL Images
        def base64_to_pil(base64_str):
            if base64_str.startswith('data:image'):
                base64_str = base64_str.split(',')[1]
            img_data = base64.b64decode(base64_str)
            return Image.open(io.BytesIO(img_data))
        
        original_img = base64_to_pil(original_image_data)
        enhanced_img = base64_to_pil(enhanced_image_data)
        
        # Calculate image dimensions to fit side by side on page
        img_width = 3.2 * inch
        img_height = 2.4 * inch
        
        # Labels for both images
        c.setFont("Helvetica-Bold", 14)
        c.drawString(1*inch, height - 2*inch, "Original Image")
        c.drawString(4.5*inch, height - 2*inch, "Enhanced Image")
        
        # Original Image (Left side)
        orig_temp = io.BytesIO()
        original_img.save(orig_temp, format='PNG')
        orig_temp.seek(0)
        c.drawImage(ImageReader(orig_temp), 1*inch, height - 4.8*inch, 
                    width=img_width, height=img_height, preserveAspectRatio=True)
        
        # Enhanced Image (Right side)
        enh_temp = io.BytesIO()
        enhanced_img.save(enh_temp, format='PNG')
        enh_temp.seek(0)
        c.drawImage(ImageReader(enh_temp), 4.5*inch, height - 4.8*inch, 
                    width=img_width, height=img_height, preserveAspectRatio=True)
        
        # Quality Metrics Section
        c.setFont("Helvetica-Bold", 16)
        c.drawString(1*inch, height - 5.5*inch, "Quality Metrics")
        
        c.setFont("Helvetica", 12)
        y_position = height - 5.9*inch
        
        # Display metrics
        metric_names = {
            "ssim": "SSIM (Structural Similarity Index)",
            "uqim": "UQIM (Underwater Quality Image Metric)",
            "psnr": "PSNR (Peak Signal-to-Noise Ratio)",
            "uciqe": "UCIQE (Underwater Color Image Quality)",
            "niqe": "NIQE (Natural Image Quality Evaluator)"
        }
        
        for key, name in metric_names.items():
            if key in metrics and metrics[key] is not None:
                value = metrics[key]
                if key == "psnr":
                    display_value = f"{value:.2f} dB"
                else:
                    display_value = f"{value:.3f}"
                
                c.setFont("Helvetica-Bold", 11)
                c.drawString(1*inch, y_position, f"{name}:")
                c.setFont("Helvetica", 11)
                c.drawString(4.5*inch, y_position, display_value)
                y_position -= 0.25*inch
        
        # Footer
        c.setFont("Helvetica-Oblique", 9)
        c.drawString(1*inch, 0.5*inch, "Jal Netra - Underwater Image Enhancement System")
        
        # Finalize PDF
        c.save()
        
        # Get PDF bytes
        pdf_buffer.seek(0)
        pdf_bytes = pdf_buffer.getvalue()
        
        # Encode to base64
        pdf_base64 = base64.b64encode(pdf_bytes).decode('utf-8')
        
        return jsonify({
            "success": True,
            "report": f"data:application/pdf;base64,{pdf_base64}",
            "filename": f"enhancement_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
        })
        
    except Exception as e:
        print(f"Error generating report: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": f"Failed to generate report: {str(e)}"}), 500

@app.route("/generate_detection_report", methods=["POST"])
def generate_detection_report():
    """Generate a PDF report with original and detected images with confidence scores and explanations"""
    from reportlab.lib.pagesizes import letter, A4
    from reportlab.lib.units import inch
    from reportlab.pdfgen import canvas
    from reportlab.lib.utils import ImageReader
    import io
    
    try:
        data = request.get_json()
        original_image_data = data.get("originalImage")
        detected_image_data = data.get("detectedImage")
        detections = data.get("detections", [])
        metrics = data.get("metrics", {})
        
        if not original_image_data or not detected_image_data:
            return jsonify({"error": "Missing image data"}), 400
        
        # Create PDF in memory
        pdf_buffer = io.BytesIO()
        c = canvas.Canvas(pdf_buffer, pagesize=letter)
        width, height = letter
        
        # Title
        c.setFont("Helvetica-Bold", 24)
        c.drawString(1*inch, height - 1*inch, "Threat Detection Report")
        
        # Timestamp
        c.setFont("Helvetica", 10)
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        c.drawString(1*inch, height - 1.3*inch, f"Generated on: {timestamp}")
        
        # Convert base64 images to PIL Images
        def base64_to_pil(base64_str):
            if base64_str.startswith('data:image'):
                base64_str = base64_str.split(',')[1]
            elif base64_str.startswith('http'):
                # If it's a URL, fetch it
                import requests
                response = requests.get(base64_str)
                return Image.open(io.BytesIO(response.content))
            img_data = base64.b64decode(base64_str)
            return Image.open(io.BytesIO(img_data))
        
        original_img = base64_to_pil(original_image_data)
        detected_img = base64_to_pil(detected_image_data)
        
        # Calculate image dimensions to fit side by side on page
        img_width = 3.2 * inch
        img_height = 2.4 * inch
        
        # Labels for both images
        c.setFont("Helvetica-Bold", 14)
        c.drawString(1*inch, height - 2*inch, "Original Image")
        c.drawString(4.5*inch, height - 2*inch, "Detected Output")
        
        # Original Image (Left side)
        orig_temp = io.BytesIO()
        original_img.save(orig_temp, format='PNG')
        orig_temp.seek(0)
        c.drawImage(ImageReader(orig_temp), 1*inch, height - 4.8*inch, 
                    width=img_width, height=img_height, preserveAspectRatio=True)
        
        # Detected Image (Right side)
        det_temp = io.BytesIO()
        detected_img.save(det_temp, format='PNG')
        det_temp.seek(0)
        c.drawImage(ImageReader(det_temp), 4.5*inch, height - 4.8*inch, 
                    width=img_width, height=img_height, preserveAspectRatio=True)
        
        # Detection Results Section
        c.setFont("Helvetica-Bold", 16)
        c.drawString(1*inch, height - 5.5*inch, "Detection Results")
        
        y_position = height - 5.9*inch
        
        if detections and len(detections) > 0:
            c.setFont("Helvetica-Bold", 12)
            c.drawString(1*inch, y_position, f"Total Detections: {len(detections)}")
            y_position -= 0.3*inch
            
            for idx, det in enumerate(detections, 1):
                threat_class = det.get('class', 'Unknown')
                confidence = det.get('confidence', 0)
                risk_level = det.get('risk_level', 'UNKNOWN')
                explanation = det.get('explanation', 'No explanation available')
                
                # Detection header
                c.setFont("Helvetica-Bold", 11)
                c.drawString(1*inch, y_position, f"Detection {idx}: {threat_class.upper()}")
                y_position -= 0.2*inch
                
                # Confidence score
                c.setFont("Helvetica", 10)
                c.drawString(1.2*inch, y_position, f"Confidence: {confidence}%")
                y_position -= 0.2*inch
                
                # Risk level
                c.setFont("Helvetica-Bold", 10)
                c.drawString(1.2*inch, y_position, f"Risk Level: {risk_level}")
                y_position -= 0.2*inch
                
                # Explanation (word wrap)
                c.setFont("Helvetica", 9)
                max_width = 6.5 * inch
                words = explanation.split()
                line = ""
                for word in words:
                    test_line = line + word + " "
                    if c.stringWidth(test_line, "Helvetica", 9) < max_width:
                        line = test_line
                    else:
                        c.drawString(1.2*inch, y_position, line)
                        y_position -= 0.15*inch
                        line = word + " "
                        if y_position < 1*inch:
                            c.showPage()
                            y_position = height - 1*inch
                            c.setFont("Helvetica", 9)
                
                if line:
                    c.drawString(1.2*inch, y_position, line)
                    y_position -= 0.25*inch
                
                if y_position < 1*inch:
                    c.showPage()
                    y_position = height - 1*inch
        else:
            c.setFont("Helvetica", 11)
            c.drawString(1*inch, y_position, "No threats detected in the image.")
            y_position -= 0.3*inch
        
        # Quality Metrics Section (if available)
        if metrics:
            y_position -= 0.2*inch
            c.setFont("Helvetica-Bold", 14)
            c.drawString(1*inch, y_position, "Quality Metrics")
            y_position -= 0.25*inch
            
            c.setFont("Helvetica", 10)
            metric_names = {
                "ssim": "SSIM",
                "uqim": "UQIM",
                "psnr": "PSNR (dB)",
                "uciqe": "UCIQE",
                "niqe": "NIQE"
            }
            
            for key, name in metric_names.items():
                if key in metrics and metrics[key] is not None:
                    value = metrics[key]
                    display_value = f"{value:.2f}" if key == "psnr" else f"{value:.3f}"
                    c.drawString(1*inch, y_position, f"{name}: {display_value}")
                    y_position -= 0.2*inch
                    if y_position < 1*inch:
                        c.showPage()
                        y_position = height - 1*inch
                        c.setFont("Helvetica", 10)
        
        # Footer
        if y_position > 0.5*inch:
            c.setFont("Helvetica-Oblique", 9)
            c.drawString(1*inch, 0.5*inch, "Jal Netra - Underwater Threat Detection System")
        
        # Finalize PDF
        c.save()
        
        # Get PDF bytes
        pdf_buffer.seek(0)
        pdf_bytes = pdf_buffer.getvalue()
        
        # Encode to base64
        pdf_base64 = base64.b64encode(pdf_bytes).decode('utf-8')
        
        return jsonify({
            "success": True,
            "report": f"data:application/pdf;base64,{pdf_base64}",
            "filename": f"detection_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
        })
        
    except Exception as e:
        print(f"Error generating detection report: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": f"Failed to generate report: {str(e)}"}), 500

@app.route("/enhance_detect", methods=["POST"])
def enhance_then_detect_image():
    """Enhance an uploaded image and run threat detection on the enhanced result."""
    if "image" not in request.files:
        return jsonify({"error": "No image uploaded"}), 400
    # Use local YOLOv5 detect.py; no detector object required

    file = request.files["image"]
    filename = secure_filename(file.filename) if file.filename else "unknown"
    username = request.form.get("username", "anonymous")  # Get username from form data
    img = Image.open(file.stream).convert("RGB")

    # Enhance via Raune
    in_tensor = transform(img).unsqueeze(0)
    with torch.no_grad():
        out_tensor = model(in_tensor)
    out_t = (out_tensor.squeeze(0) * 0.5 + 0.5).clamp(0, 1)
    enhanced_pil = transforms.ToPILImage()(out_t)

    # Save temporary enhanced image for detector
    backend_dir = os.path.dirname(os.path.abspath(__file__))
    temp_dir = os.path.join(backend_dir, "temp")
    os.makedirs(temp_dir, exist_ok=True)
    ts = time.strftime("%Y%m%d-%H%M%S")
    temp_enh_path = os.path.join(temp_dir, f"enh_tmp_{ts}.png")
    enhanced_pil.save(temp_enh_path)

    # Run local YOLOv5 detect using repository code (no torch.hub)
    try:
        import sys
        yolo_root = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'threat', 'yolov5')
        if yolo_root not in sys.path:
            sys.path.append(yolo_root)
        from detect import run as yolo_run
        weights_local = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'threat', 'weights', 'best.pt')
        # Execute detection on the ENHANCED image only
        # Route results to a deterministic folder for easy lookup
        runs_dir = os.path.join(backend_dir, 'threat', 'yolov5', 'runs', 'detect')
        exp_name = f"enh_{ts}"
        yolo_run(
            weights=weights_local,
            source=temp_enh_path,
            conf_thres=0.25,
            iou_thres=0.45,
            project=runs_dir,
            name=exp_name,
            exist_ok=True,
            nosave=False,
            save_txt=True,
        )
    except Exception as e:
        return jsonify({"error": f"YOLOv5 local detection failed: {e}"}), 500

    # Save enhanced image to outputs
    outputs_dir = os.path.join(backend_dir, "outputs")
    os.makedirs(outputs_dir, exist_ok=True)
    enh_out_path = os.path.join(outputs_dir, f"enhanced_{ts}.png")
    enhanced_pil.save(enh_out_path)

    # Prepare annotated path (YOLOv5 saves using the same filename in the project/name directory)
    annotated_path = os.path.join(runs_dir, exp_name, os.path.basename(temp_enh_path))
    if not os.path.exists(annotated_path):
        # Fallback: scan the run folder if exact path not found
        try:
            if os.path.isdir(os.path.join(runs_dir, exp_name)):
                for root, _, files in os.walk(os.path.join(runs_dir, exp_name)):
                    for f in files:
                        if f.lower().endswith((".png", ".jpg", ".jpeg")):
                            annotated_path = os.path.join(root, f)
                            raise StopIteration
        except StopIteration:
            pass
        except Exception as e:
            print(f"Failed to locate annotated detection image in fallback scan: {e}")

    # Build base64 for enhanced image
    bio = io.BytesIO()
    enhanced_pil.save(bio, format='PNG')
    bio.seek(0)
    b64_image = base64.b64encode(bio.read()).decode('utf-8')

    # Build base64 for annotated image (if available)
    annotated_b64 = None
    try:
        if annotated_path and os.path.exists(annotated_path):
            with open(annotated_path, 'rb') as f:
                annotated_b64 = base64.b64encode(f.read()).decode('utf-8')
    except Exception as e:
        print(f"Failed to encode annotated image: {e}")

    # Compute metrics similar to /enhance (PSNR, SSIM, UQI) comparing enhanced vs input
    import torch as _torch

    def _tensor_from_pil(pil_img):
        t = transform(pil_img).unsqueeze(0).squeeze(0)
        # denorm to [0,1]
        t = (t * 0.5) + 0.5
        return t.clamp(0, 1)

    def _psnr(a, b, max_val=1.0):
        mse = _torch.mean((a - b) ** 2)
        if mse.item() == 0:
            return 100.0
        return (20 * _torch.log10(_torch.tensor(max_val)) - 10 * _torch.log10(mse)).item()

    def _ssim(a, b):
        C1 = 0.01 ** 2
        C2 = 0.03 ** 2
        vals = []
        for c in range(a.shape[0]):
            ax = a[c]
            bx = b[c]
            mu_x = _torch.mean(ax)
            mu_y = _torch.mean(bx)
            sigma_x = _torch.var(ax)
            sigma_y = _torch.var(bx)
            sigma_xy = _torch.mean((ax - mu_x) * (bx - mu_y))
            num = (2 * mu_x * mu_y + C1) * (2 * sigma_xy + C2)
            den = (mu_x ** 2 + mu_y ** 2 + C1) * (sigma_x + sigma_y + C2)
            ssim_c = (num / (den + 1e-12)).clamp(0, 1)
            vals.append(ssim_c)
        return _torch.stack(vals).mean().item()

    def _uqi(a, b):
        vals = []
        for c in range(a.shape[0]):
            ax = a[c].flatten()
            bx = b[c].flatten()
            mu_x = _torch.mean(ax)
            mu_y = _torch.mean(bx)
            sigma_x = _torch.var(ax)
            sigma_y = _torch.var(bx)
            cov_xy = _torch.mean((ax - mu_x) * (bx - mu_y))
            num = 4 * mu_x * mu_y * cov_xy
            den = (mu_x ** 2 + mu_y ** 2) * (sigma_x + sigma_y)
            uqi_c = (num / (den + 1e-12)).clamp(-1, 1)
            vals.append(uqi_c)
        return _torch.stack(vals).mean().item()

    in_den = _tensor_from_pil(img)
    out_den = _tensor_from_pil(enhanced_pil)
    psnr_val = _psnr(out_den, in_den)
    ssim_val = _ssim(out_den, in_den)
    uqi_val = _uqi(out_den, in_den)

    # Additional no-reference metrics on enhanced image
    try:
        enhanced_np2 = np.array(enhanced_pil.convert('RGB'))
    except Exception:
        enhanced_np2 = None
    uciqe_val = compute_uciqe(enhanced_np2) if enhanced_np2 is not None else None
    niqe_val = compute_niqe(enhanced_np2) if enhanced_np2 is not None else None
    try:
        print(f"[metrics] image NIQE: {niqe_val}, UCIQE: {uciqe_val}")
    except Exception:
        pass

    # Cleanup temp
    try:
        os.remove(temp_enh_path)
    except Exception:
        pass

    # Parse actual YOLO detections from labels
    detections = []
    confidence_scores = []
    labels_dir = os.path.join(backend_dir, 'threat', 'yolov5', 'runs', 'detect', exp_name, 'labels')
    # YOLO names the label file using the source image name; here it's temp_enh_path's basename
    label_file = os.path.splitext(os.path.basename(temp_enh_path))[0] + '.txt'
    label_path = os.path.join(labels_dir, label_file)
    
    if os.path.exists(label_path):
        try:
            with open(label_path, 'r') as lf:
                for line in lf:
                    parts = line.strip().split()
                    # yolov5 txt format: class_id x y w h [confidence]
                    if len(parts) >= 5:
                        class_id = parts[0]
                        try:
                            class_idx = int(class_id)
                            label = YOLO_NAMES[class_idx] if 0 <= class_idx < len(YOLO_NAMES) else f"object_class_{class_id}"
                        except Exception:
                            label = f"object_class_{class_id}"
                        detections.append(label)
                        if len(parts) >= 6:
                            try:
                                confidence_scores.append(float(parts[5]))
                            except Exception:
                                pass
                        else:
                            # Confidence not present in label file; pad with None to align indices
                            confidence_scores.append(None)
        except Exception as e:
            print(f"Failed to parse detections: {e}")
    
    # Hotfix: correct label swap between 'mine' and 'diver' before logging
    try:
        if isinstance(detections, list) and detections:
            fixed = []
            for d in detections:
                if d == 'mine':
                    fixed.append('mine')
                elif d == 'diver':
                    fixed.append('diver')
                else:
                    fixed.append(d)
            detections = fixed
    except Exception:
        pass

    # Log ONLY detection activity (not enhancement)
    log_detection(
        username=username,
        image_name=filename,
        detections=detections if detections else ["no_threats"],
        confidence_scores=confidence_scores if confidence_scores else ([None] * len(detections)),
        annotated_path=annotated_path if annotated_path and os.path.exists(annotated_path) else None,
        detection_count=len(detections) if detections else 0,
    )

    # Return
    return jsonify({
        "flow": "enhance->detect",
        "enhanced_image": f"data:image/png;base64,{b64_image}",
        "enhanced_file": enh_out_path,
        "annotated_file": annotated_path,
        "annotated_image": (f"data:image/png;base64,{annotated_b64}" if annotated_b64 else None),
        # Provide a web-accessible URL for annotated file if base64 is unavailable
        "annotated_url": (f"/detect_download?path={annotated_path}" if annotated_path and os.path.exists(annotated_path) else None),
        "detector": "yolov5-local",
        "weights": weights_local,
        "metrics": {
            "psnr": round(psnr_val, 3),
            "ssim": round(ssim_val, 3),
            "uqi": round(uqi_val, 3),
            "uciqe": (round(float(uciqe_val), 3) if isinstance(uciqe_val, (int, float)) else None),
            "niqe": (round(float(niqe_val), 3) if isinstance(niqe_val, (int, float)) else None),
        },
    })

@app.route("/explain_detection", methods=["POST"])
def explain_detection():
    """Generate Grad-CAM explainability for threat detection"""
    try:
        data = request.get_json()
        image_data = data.get("image")
        detections = data.get("detections", [])
        
        if not image_data:
            return jsonify({"error": "Missing image data"}), 400
        
        # Convert base64 to image
        if image_data.startswith('data:image'):
            image_data = image_data.split(',')[1]
        img_bytes = base64.b64decode(image_data)
        img_array = np.frombuffer(img_bytes, dtype=np.uint8)
        img = cv2.imdecode(img_array, cv2.IMREAD_COLOR)
        
        # Save temporary image
        backend_dir = os.path.dirname(os.path.abspath(__file__))
        temp_dir = os.path.join(backend_dir, "temp")
        os.makedirs(temp_dir, exist_ok=True)
        ts = time.strftime("%Y%m%d-%H%M%S")
        temp_path = os.path.join(temp_dir, f"explain_{ts}.jpg")
        cv2.imwrite(temp_path, img)
        
        # Load YOLOv5 model for Grad-CAM
        try:
            weights_path = os.path.join(backend_dir, 'threat', 'weights', 'best.pt')
            yolo_model = torch.hub.load('ultralytics/yolov5', 'custom', 
                                       path=weights_path, force_reload=False)
            yolo_model.eval()
            
            # Import Grad-CAM explainer
            sys.path.insert(0, os.path.join(backend_dir, 'threat'))
            from gradcam_explainer import (
                YOLOv5GradCAM, apply_colormap, overlay_heatmap, 
                generate_threat_explanation, get_detailed_threat_info
            )
            
            # Prepare input - use file path instead of tensor for better compatibility
            # Run detection first to get results
            results = yolo_model(temp_path)
            
            # Parse detection results
            # Results from yolov5 with file path input provide pandas format
            try:
                detections_df = results.pandas().xyxy[0]
            except AttributeError:
                # Fallback: results is raw tensor, parse manually
                print("Warning: Got tensor results, parsing manually")
                if isinstance(results, tuple):
                    results = results[0]
                
                # Convert tensor results to dataframe-like format
                if torch.is_tensor(results) and results.dim() == 3:
                    results = results[0]  # Get first batch
                
                detections_list = []
                if torch.is_tensor(results) and len(results) > 0:
                    for det in results:
                        if len(det) >= 6:
                            detections_list.append({
                                'xmin': det[0].item(),
                                'ymin': det[1].item(),
                                'xmax': det[2].item(),
                                'ymax': det[3].item(),
                                'confidence': det[4].item(),
                                'class': int(det[5].item()),
                                'name': class_names.get(int(det[5].item()), f"class_{int(det[5].item())}")
                            })
                
                import pandas as pd
                detections_df = pd.DataFrame(detections_list)
            
            # Prepare tensor for Grad-CAM
            img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            img_tensor = torch.from_numpy(img_rgb).permute(2, 0, 1).float() / 255.0
            img_tensor = img_tensor.unsqueeze(0)
            
            # Class names
            class_names = yolo_model.names if hasattr(yolo_model, 'names') else {0: 'diver', 1: 'mine', 2: 'submarine'}
            
            explanations = []
            heatmap_images = []
            
            # Generate explanations for each detection
            if len(detections_df) > 0:
                # Initialize Grad-CAM (might fail, we have fallback)
                try:
                    gradcam = YOLOv5GradCAM(yolo_model)
                except Exception as e:
                    print(f"Grad-CAM initialization failed: {e}, using bbox-based heatmaps")
                    gradcam = None
                
                for idx, row in detections_df.iterrows():
                    bbox = [row['xmin'], row['ymin'], row['xmax'], row['ymax']]
                    conf = row['confidence']
                    cls = int(row['class'])
                    
                    class_name = class_names.get(cls, row['name']) if isinstance(class_names, dict) else row['name']
                    
                    # Generate Grad-CAM or fallback heatmap
                    if gradcam:
                        cam = gradcam.generate_cam(img_tensor, target_class=cls, target_bbox=bbox)
                    else:
                        # Create simple bbox-based heatmap
                        h, w = img.shape[:2]
                        cam = np.zeros((h, w), dtype=np.float32)
                        x1, y1, x2, y2 = map(int, bbox)
                        center_x = (x1 + x2) // 2
                        center_y = (y1 + y2) // 2
                        for i in range(h):
                            for j in range(w):
                                dist = np.sqrt((i - center_y)**2 + (j - center_x)**2)
                                max_dist = max(abs(y2 - y1), abs(x2 - x1))
                                if max_dist > 0:
                                    cam[i, j] = np.exp(-(dist**2) / (2 * (max_dist / 2)**2))
                    
                    
                    if cam is not None:
                        # Apply colormap
                        colored_cam = apply_colormap(cam)
                        
                        # Overlay on original image
                        overlayed = overlay_heatmap(img.copy(), colored_cam, alpha=0.5)
                        
                        # Draw bounding box
                        x1, y1, x2, y2 = map(int, bbox)
                        cv2.rectangle(overlayed, (x1, y1), (x2, y2), (0, 255, 0), 3)
                        label = f"{class_name}: {conf:.2f}"
                        
                        # Add label background
                        (label_w, label_h), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)
                        cv2.rectangle(overlayed, (x1, y1 - label_h - 10), (x1 + label_w, y1), (0, 255, 0), -1)
                        cv2.putText(overlayed, label, (x1, y1 - 5), 
                                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2)
                        
                        # Convert to base64
                        _, buffer = cv2.imencode('.jpg', overlayed)
                        heatmap_b64 = base64.b64encode(buffer).decode('utf-8')
                        heatmap_images.append(f"data:image/jpeg;base64,{heatmap_b64}")
                        
                        # Generate explanation
                        explanation_text = generate_threat_explanation(class_name, conf, cam)
                        threat_info = get_detailed_threat_info(class_name)
                        
                        explanations.append({
                            'class': class_name,
                            'confidence': round(conf * 100, 1),
                            'bbox': bbox if isinstance(bbox, list) else bbox.tolist(),
                            'explanation': explanation_text,
                            'threat_info': threat_info,
                            'heatmap_index': idx
                        })
            
            # Clean up
            if os.path.exists(temp_path):
                os.remove(temp_path)
            
            return jsonify({
                "success": True,
                "explanations": explanations,
                "heatmap_images": heatmap_images,
                "total_detections": len(explanations)
            })
            
        except Exception as e:
            print(f"Error in Grad-CAM generation: {str(e)}")
            import traceback
            traceback.print_exc()
            return jsonify({"error": f"Grad-CAM failed: {str(e)}"}), 500
            
    except Exception as e:
        print(f"Error in explain_detection: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": f"Explanation generation failed: {str(e)}"}), 500

@app.route("/enhance_video", methods=["POST"])
def enhance_video():
    """Enhance an uploaded video frame-by-frame and return a downloadable file path.
    Keeps existing image endpoint unchanged.
    """
    if "video" not in request.files:
        return jsonify({"error": "No video uploaded"}), 400

    up = request.files["video"]
    filename = secure_filename(up.filename) if up.filename else "video.mp4"
    
    # Extract username for logging
    username = request.form.get('username', 'anonymous')
    if not is_video_file(filename):
        return jsonify({"error": f"Unsupported video format: {filename}"}), 400

    backend_dir = os.path.dirname(os.path.abspath(__file__))
    temp_dir = os.path.join(backend_dir, "temp")
    os.makedirs(temp_dir, exist_ok=True)
    src_path = os.path.join(temp_dir, filename)
    up.save(src_path)

    # Open video
    cap = cv2.VideoCapture(src_path)
    if not cap.isOpened():
        return jsonify({"error": "Failed to open video"}), 400

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 640)
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 480)

    # Writer (MP4 via FFmpeg - H.264 + yuv420p for browser compatibility)
    outputs_dir = os.path.join(backend_dir, "outputs")
    os.makedirs(outputs_dir, exist_ok=True)
    ts = time.strftime("%Y%m%d-%H%M%S")
    out_name = f"enhanced_{ts}.mp4"
    out_path = os.path.join(outputs_dir, out_name)
    # imageio will download a local ffmpeg binary if needed via imageio-ffmpeg
    print(f"[enhance_video] Received upload '{filename}', writing to {out_path}")
    writer = imageio.get_writer(
        out_path,
        fps=max(fps, 1.0),
        codec="libx264",
        format="FFMPEG",
        ffmpeg_params=["-pix_fmt", "yuv420p", "-movflags", "+faststart"],
    )

    psnr_vals, ssim_vals, uqi_vals = [], [], []
    uciqe_vals, niqe_vals = [], []

    # Local helpers
    import torch as _torch
    def _denorm(t):
        t = (t * 0.5) + 0.5
        return t.clamp(0, 1)
    def _psnr(a, b, max_val=1.0):
        mse = _torch.mean((a - b) ** 2)
        if mse.item() == 0:
            return 100.0
        return (20 * _torch.log10(_torch.tensor(max_val)) - 10 * _torch.log10(mse)).item()
    def _ssim(a, b):
        C1 = 0.01 ** 2
        C2 = 0.03 ** 2
        vals = []
        for c in range(a.shape[0]):
            ax = a[c]
            bx = b[c]
            mu_x = _torch.mean(ax)
            mu_y = _torch.mean(bx)
            sigma_x = _torch.var(ax)
            sigma_y = _torch.var(bx)
            sigma_xy = _torch.mean((ax - mu_x) * (bx - mu_y))
            num = (2 * mu_x * mu_y + C1) * (2 * sigma_xy + C2)
            den = (mu_x ** 2 + mu_y ** 2 + C1) * (sigma_x + sigma_y + C2)
            ssim_c = (num / (den + 1e-12)).clamp(0, 1)
            vals.append(ssim_c)
        return _torch.stack(vals).mean().item()
    def _uqi(a, b):
        vals = []
        for c in range(a.shape[0]):
            ax = a[c].flatten()
            bx = b[c].flatten()
            mu_x = _torch.mean(ax)
            mu_y = _torch.mean(bx)
            sigma_x = _torch.var(ax)
            sigma_y = _torch.var(bx)
            cov_xy = _torch.mean((ax - mu_x) * (bx - mu_y))
            num = 4 * mu_x * mu_y * cov_xy
            den = (mu_x ** 2 + mu_y ** 2) * (sigma_x + sigma_y)
            uqi_c = (num / (den + 1e-12)).clamp(-1, 1)
            vals.append(uqi_c)
        return _torch.stack(vals).mean().item()

    # Pad frames to multiples of 16 to avoid FFmpeg macroblock resizing
    def _pad_mb16(arr):
        h, w = arr.shape[:2]
        new_w = ((w + 15) // 16) * 16
        new_h = ((h + 15) // 16) * 16
        if new_w != w or new_h != h:
            arr = cv2.copyMakeBorder(
                arr,
                top=0,
                bottom=new_h - h,
                left=0,
                right=new_w - w,
                borderType=cv2.BORDER_CONSTANT,
                value=[0, 0, 0],
            )
        return arr

    # Process frames: enhance each, write to output
    frames = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            frames += 1
            # Convert to RGB
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            pil_in = Image.fromarray(rgb)
            in_tensor = transform(pil_in).unsqueeze(0)
            with torch.no_grad():
                out_tensor = model(in_tensor)
            in_t = _denorm(in_tensor.squeeze(0))
            out_t = _denorm(out_tensor.squeeze(0))

            # Metrics
            try:
                psnr_vals.append(_psnr(out_t, in_t))
                ssim_vals.append(_ssim(out_t, in_t))
                uqi_vals.append(_uqi(out_t, in_t))
            except Exception:
                pass

            # To numpy image (RGB) and resize to original dimensions
            out_img = transforms.ToPILImage()(out_t)
            out_np = np.array(out_img)
            if (out_np.shape[1], out_np.shape[0]) != (width, height):
                out_np = cv2.resize(out_np, (width, height), interpolation=cv2.INTER_CUBIC)
            # Ensure dimensions divisible by 16 for H.264 macroblocks
            out_np = _pad_mb16(out_np)

            # No-reference metrics on enhanced frame (RGB uint8)
            try:
                u_v = compute_uciqe(out_np)
                if isinstance(u_v, (int, float)):
                    uciqe_vals.append(float(u_v))
            except Exception:
                pass
            try:
                n_v = compute_niqe(out_np)
                if isinstance(n_v, (int, float)):
                    niqe_vals.append(float(n_v))
            except Exception:
                pass
            try:
                print(f"[metrics] video frame NIQE: {n_v if 'n_v' in locals() else None}, UCIQE: {u_v if 'u_v' in locals() else None}")
            except Exception:
                pass
            writer.append_data(out_np)
    finally:
        cap.release()
        try:
            writer.close()
        except Exception:
            pass
        print(f"[enhance_video] Saved enhanced video: {out_path}")
        # Clean temp upload
        try:
            os.remove(src_path)
        except Exception:
            pass

    def _avg(xs):
        return round(float(sum(xs) / max(len(xs), 1)), 3)

    # Log enhancement activity
    log_enhancement(
        username=username,
        image_name=filename,
        operation_type="video_enhancement",
        metrics={
            "psnr": _avg(psnr_vals),
            "ssim": _avg(ssim_vals),
            "uqi": _avg(uqi_vals),
            "uciqe": _avg(uciqe_vals) if uciqe_vals else None,
            "niqe": _avg(niqe_vals) if niqe_vals else None,
        }
    )

    # Respond with output file info
    return jsonify({
        "video_file": f"/outputs/{out_name}",
        "video_url": f"/download/{out_name}",
        "frames": frames,
        "metrics": {
            "psnr": _avg(psnr_vals),
            "ssim": _avg(ssim_vals),
            "uqi": _avg(uqi_vals),
            "uciqe": _avg(uciqe_vals) if uciqe_vals else None,
            "niqe": _avg(niqe_vals) if niqe_vals else None,
        }
    })

@app.route("/enhance_detect_video", methods=["POST"])
def enhance_detect_video():
    """Enhance an uploaded video frame-by-frame and run YOLOv5 on enhanced frames.
    Returns output video path and a preview annotated frame.
    """
    if "video" not in request.files:
        return jsonify({"error": "No video uploaded"}), 400

    up = request.files["video"]
    filename = secure_filename(up.filename) if up.filename else "video.mp4"
    
    # Extract username for logging
    username = request.form.get('username', 'anonymous')
    if not is_video_file(filename):
        return jsonify({"error": f"Unsupported video format: {filename}"}), 400

    backend_dir = os.path.dirname(os.path.abspath(__file__))
    temp_dir = os.path.join(backend_dir, "temp")
    os.makedirs(temp_dir, exist_ok=True)
    src_path = os.path.join(temp_dir, filename)
    up.save(src_path)

    cap = cv2.VideoCapture(src_path)
    if not cap.isOpened():
        return jsonify({"error": "Failed to open video"}), 400

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 640)
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 480)

    # Output video with detections
    outputs_dir = os.path.join(backend_dir, "outputs")
    os.makedirs(outputs_dir, exist_ok=True)
    ts = time.strftime("%Y%m%d-%H%M%S")
    out_name = f"enh_detect_{ts}.mp4"
    out_path = os.path.join(outputs_dir, out_name)

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(out_path, fourcc, fps, (width, height))

    # Prepare YOLO environment
    yolo_root = os.path.join(backend_dir, 'threat', 'yolov5')
    if yolo_root not in sys.path:
        sys.path.append(yolo_root)
    from detect import run as yolo_run
    weights_local = os.path.join(backend_dir, 'threat', 'weights', 'best.pt')
    run_dir = os.path.join(backend_dir, 'threat', 'yolov5', 'runs', 'detect')
    exp_name = f"enh_vid_{ts}"

    # Temporary enhanced frame path
    frame_tmp = os.path.join(temp_dir, f"enh_frame_{ts}.png")
    preview_path = None

    # Metric accumulators
    psnr_vals, ssim_vals, uqi_vals = [], [], []
    uciqe_vals, niqe_vals = [], []
    # Detection confidence accumulators
    det_conf_vals = []

    # Simple preprocessing utilities
    def _auto_white_balance(img_bgr):
        # Gray-world assumption
        img = img_bgr.astype(np.float32)
        mean_b, mean_g, mean_r = img[...,0].mean(), img[...,1].mean(), img[...,2].mean()
        mean_gray = (mean_b + mean_g + mean_r) / 3.0
        scale_b = mean_gray / (mean_b + 1e-6)
        scale_g = mean_gray / (mean_g + 1e-6)
        scale_r = mean_gray / (mean_r + 1e-6)
        img[...,0] *= scale_b
        img[...,1] *= scale_g
        img[...,2] *= scale_r
        img = np.clip(img, 0, 255).astype(np.uint8)
        return img

    def _red_compensation(img_bgr, gain=1.15):
        img = img_bgr.astype(np.float32)
        img[...,2] *= gain
        img = np.clip(img, 0, 255).astype(np.uint8)
        return img

    def _estimate_haze(img_bgr):
        # Use dark channel prior proxy: lower dark channel mean -> less haze; higher -> more haze
        min_channel = np.min(img_bgr, axis=2)
        dc_mean = float(min_channel.mean()) / 255.0
        # Also consider contrast
        gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
        contrast = float(gray.std()) / 255.0
        # Haze score: high when dc_mean high and contrast low
        return dc_mean * (1.0 - contrast)

    def _adaptive_thresholds(haze_score):
        # Base thresholds
        conf = 0.25
        iou = 0.45
        # If haze is high, lower confidence to allow detections
        if haze_score > 0.3:
            conf = 0.2
        if haze_score > 0.5:
            conf = 0.15
        # Slightly raise IoU in clearer scenes
        if haze_score < 0.15:
            iou = 0.5
        return conf, iou

    frame_idx = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            # Automatic preprocessing (no toggles): AWB + red compensation
            pre_bgr = _auto_white_balance(frame)
            pre_bgr = _red_compensation(pre_bgr)

            # Estimate haze and set adaptive thresholds
            haze_score = _estimate_haze(pre_bgr)
            conf_thres, iou_thres = _adaptive_thresholds(haze_score)

            # Enhance frame (model expects RGB)
            rgb = cv2.cvtColor(pre_bgr, cv2.COLOR_BGR2RGB)
            pil = Image.fromarray(rgb)
            in_tensor = transform(pil).unsqueeze(0)
            with torch.no_grad():
                out_tensor = model(in_tensor)
            out_t = (out_tensor.squeeze(0) * 0.5 + 0.5).clamp(0, 1)
            enh_pil = transforms.ToPILImage()(out_t)
            enh_pil.save(frame_tmp)

            # Run YOLO on enhanced frame; save detections into run dir
            yolo_run(
                weights=weights_local,
                source=frame_tmp,
                conf_thres=conf_thres,
                iou_thres=iou_thres,
                project=run_dir,
                name=exp_name,
                exist_ok=True,
                nosave=False,
                save_txt=True,
            )

            # Read annotated result (same filename within exp folder)
            ann_path = os.path.join(run_dir, exp_name, os.path.basename(frame_tmp))
            if os.path.exists(ann_path):
                annotated = cv2.imread(ann_path)
                if annotated is not None:
                    writer.write(annotated)
                    if preview_path is None:
                        preview_path = ann_path
                else:
                    # Fallback: write enhanced frame if reading failed
                    writer.write(cv2.cvtColor(np.array(enh_pil), cv2.COLOR_RGB2BGR))
            else:
                # If YOLO didn't save, write enhanced frame
                writer.write(cv2.cvtColor(np.array(enh_pil), cv2.COLOR_RGB2BGR))

            # Metrics per-frame comparing enhanced vs input
            import torch as _torch
            def _tensor_from_pil(pil_img):
                t = transform(pil_img).unsqueeze(0).squeeze(0)
                t = (t * 0.5) + 0.5
                return t.clamp(0, 1)
            def _psnr(a, b, max_val=1.0):
                mse = _torch.mean((a - b) ** 2)
                if mse.item() == 0:
                    return 100.0
                return (20 * _torch.log10(_torch.tensor(max_val)) - 10 * _torch.log10(mse)).item()
            def _ssim(a, b):
                C1 = 0.01 ** 2
                C2 = 0.03 ** 2
                vals = []
                for c in range(a.shape[0]):
                    ax = a[c]; bx = b[c]
                    mu_x = _torch.mean(ax); mu_y = _torch.mean(bx)
                    sigma_x = _torch.var(ax); sigma_y = _torch.var(bx)
                    sigma_xy = _torch.mean((ax - mu_x) * (bx - mu_y))
                    num = (2 * mu_x * mu_y + C1) * (2 * sigma_xy + C2)
                    den = (mu_x ** 2 + mu_y ** 2 + C1) * (sigma_x + sigma_y + C2)
                    ssim_c = (num / (den + 1e-12)).clamp(0, 1)
                    vals.append(ssim_c)
                return _torch.stack(vals).mean().item()
            def _uqi(a, b):
                vals = []
                for c in range(a.shape[0]):
                    ax = a[c].flatten(); bx = b[c].flatten()
                    mu_x = _torch.mean(ax); mu_y = _torch.mean(bx)
                    sigma_x = _torch.var(ax); sigma_y = _torch.var(bx)
                    cov_xy = _torch.mean((ax - mu_x) * (bx - mu_y))
                    num = 4 * mu_x * mu_y * cov_xy
                    den = (mu_x ** 2 + mu_y ** 2) * (sigma_x + sigma_y)
                    uqi_c = (num / (den + 1e-12)).clamp(-1, 1)
                    vals.append(uqi_c)
                return _torch.stack(vals).mean().item()
            in_den = _tensor_from_pil(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
            out_den = _tensor_from_pil(enh_pil)
            psnr_val = _psnr(out_den, in_den)
            ssim_val = _ssim(out_den, in_den)
            uqi_val = _uqi(out_den, in_den)
            try:
                psnr_vals.append(psnr_val)
                ssim_vals.append(ssim_val)
                uqi_vals.append(uqi_val)
            except Exception:
                pass

            # No-reference metrics on enhanced frame
            try:
                enh_np = np.array(enh_pil.convert('RGB'))
            except Exception:
                enh_np = None
            if enh_np is not None:
                try:
                    u_val = compute_uciqe(enh_np)
                    if isinstance(u_val, (int, float)):
                        uciqe_vals.append(float(u_val))
                except Exception:
                    pass
                try:
                    n_val = compute_niqe(enh_np)
                    if isinstance(n_val, (int, float)):
                        niqe_vals.append(float(n_val))
                except Exception:
                    pass

            # Parse detection confidences from labels if present
            labels_dir = os.path.join(run_dir, exp_name, 'labels')
            label_file = os.path.splitext(os.path.basename(frame_tmp))[0] + '.txt'
            label_path = os.path.join(labels_dir, label_file)
            if os.path.exists(label_path):
                try:
                    with open(label_path, 'r') as lf:
                        for line in lf:
                            parts = line.strip().split()
                            # yolov5 txt format: class x y w h conf (conf may be present depending on version)
                            if len(parts) >= 6:
                                try:
                                    conf = float(parts[5])
                                    det_conf_vals.append(conf)
                                except Exception:
                                    pass
                except Exception:
                    pass

            frame_idx += 1
    finally:
        cap.release()
        writer.release()
        try:
            if os.path.exists(frame_tmp):
                os.remove(frame_tmp)
        except Exception:
            pass

    # Encode preview base64 if available
    preview_b64 = None
    try:
        if preview_path and os.path.exists(preview_path):
            with open(preview_path, 'rb') as f:
                preview_b64 = base64.b64encode(f.read()).decode('utf-8')
    except Exception:
        pass

    # Aggregate metrics
    def _safe_mean(vals):
        return round(float(sum(vals))/max(len(vals),1), 3) if vals else 0.0
    det_conf_summary = {
        "avg": _safe_mean(det_conf_vals),
        "min": round(min(det_conf_vals), 3) if det_conf_vals else 0.0,
        "max": round(max(det_conf_vals), 3) if det_conf_vals else 0.0,
        "count": len(det_conf_vals)
    }
    
    # Count actual unique detections from parsed labels
    detection_count = len(det_conf_vals)
    
    # Log ONLY detection activity (not enhancement)
    log_detection(
        username=username,
        image_name=filename,
        detections=[f"threats_in_{frame_idx}_frames"] if detection_count > 0 else ["no_threats"],
        confidence_scores=det_conf_vals[:10] if det_conf_vals else [],  # Store first 10 confidence scores
        annotated_path=preview_path if preview_path and os.path.exists(preview_path) else None,
        detection_count=detection_count,
    )

    return jsonify({
        "flow": "enhance->detect(video)",
        "video_out": f"/outputs/{out_name}",
        "annotated_preview": (f"data:image/png;base64,{preview_b64}" if preview_b64 else None),
        "runs_dir": os.path.join(run_dir, exp_name),
        "weights": weights_local,
        "frames": frame_idx,
        "metrics": {
            "psnr": _safe_mean(psnr_vals),
            "ssim": _safe_mean(ssim_vals),
            "uqi": _safe_mean(uqi_vals),
            "uciqe": _safe_mean(uciqe_vals) if uciqe_vals else None,
            "niqe": _safe_mean(niqe_vals) if niqe_vals else None,
        },
        "detection_confidence": det_conf_summary,
    })

    # Local helpers reuse same logic as image endpoint
    import torch as _torch

    def _denorm(t):
        t = (t * 0.5) + 0.5
        return t.clamp(0, 1)

    def _psnr(a, b, max_val=1.0):
        mse = _torch.mean((a - b) ** 2)
        if mse.item() == 0:
            return 100.0
        return (20 * _torch.log10(_torch.tensor(max_val)) - 10 * _torch.log10(mse)).item()

    def _ssim(a, b):
        C1 = 0.01 ** 2
        C2 = 0.03 ** 2
        vals = []
        for c in range(a.shape[0]):
            ax = a[c]
            bx = b[c]
            mu_x = _torch.mean(ax)
            mu_y = _torch.mean(bx)
            sigma_x = _torch.var(ax)
            sigma_y = _torch.var(bx)
            sigma_xy = _torch.mean((ax - mu_x) * (bx - mu_y))
            num = (2 * mu_x * mu_y + C1) * (2 * sigma_xy + C2)
            den = (mu_x ** 2 + mu_y ** 2 + C1) * (sigma_x + sigma_y + C2)
            ssim_c = (num / (den + 1e-12)).clamp(0, 1)
            vals.append(ssim_c)
        return _torch.stack(vals).mean().item()

    def _uqi(a, b):
        vals = []
        for c in range(a.shape[0]):
            ax = a[c].flatten()
            bx = b[c].flatten()
            mu_x = _torch.mean(ax)
            mu_y = _torch.mean(bx)
            sigma_x = _torch.var(ax)
            sigma_y = _torch.var(bx)
            cov_xy = _torch.mean((ax - mu_x) * (bx - mu_y))
            num = 4 * mu_x * mu_y * cov_xy
            den = (mu_x ** 2 + mu_y ** 2) * (sigma_x + sigma_y)
            uqi_c = (num / (den + 1e-12)).clamp(-1, 1)
            vals.append(uqi_c)
        return _torch.stack(vals).mean().item()

    # Process frames
    try:
        while True:
            ret, frame_bgr = cap.read()
            if not ret:
                break

            frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
            pil_in = Image.fromarray(frame_rgb)
            # Prepare tensors
            in_tensor = transform(pil_in).unsqueeze(0)
            with torch.no_grad():
                out_tensor = model(in_tensor)

            in_t = _denorm(in_tensor.squeeze(0))
            out_t = _denorm(out_tensor.squeeze(0))

            # Metrics
            psnr_vals.append(_psnr(out_t, in_t))
            ssim_vals.append(_ssim(out_t, in_t))
            uqi_vals.append(_uqi(out_t, in_t))

            # To numpy image in original resolution (RGB)
            out_img = transforms.ToPILImage()(out_t)
            out_np = np.array(out_img)
            if (out_np.shape[1], out_np.shape[0]) != (width, height):
                out_np = cv2.resize(out_np, (width, height), interpolation=cv2.INTER_CUBIC)
            writer.append_data(out_np)
    finally:
        cap.release()
        try:
            writer.close()
        except Exception:
            pass
        # Clean temp upload
        try:
            os.remove(src_path)
        except Exception:
            pass

    # Average metrics
    def _avg(xs):
        return float(sum(xs) / max(len(xs), 1))
    
    # Log enhancement activity
    log_enhancement(
        username=username,
        image_name=filename,
        operation_type="video_enhancement",
        metrics={"psnr": round(_avg(psnr_vals), 3), "ssim": round(_avg(ssim_vals), 3), "uqi": round(_avg(uqi_vals), 3)}
    )

    return jsonify({
        "video_file": out_name,
        "video_url": f"/download/{out_name}",
        "metrics": {
            "psnr": round(_avg(psnr_vals), 3),
            "ssim": round(_avg(ssim_vals), 3),
            "uqi": round(_avg(uqi_vals), 3),
        }
    })

@app.route("/download/<path:filename>", methods=["GET"])
def download_file(filename):
    outputs_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "outputs")
    return send_from_directory(outputs_dir, filename, as_attachment=False)

@app.route("/detect_download", methods=["GET"])
def detect_download():
    """Serve YOLOv5 annotated images saved under backend/threat/yolov5/runs/detect.
    Uses a query param 'path' with an absolute path; validates that it resides under backend directory.
    """
    abs_path = request.args.get('path')
    if not abs_path:
        return jsonify({"error": "Missing path"}), 400
    backend_dir = os.path.dirname(os.path.abspath(__file__))
    try:
        abs_path = os.path.abspath(abs_path)
        # Ensure the file is under backend directory to prevent path traversal
        if not abs_path.startswith(backend_dir):
            return jsonify({"error": "Invalid path"}), 400
        if not os.path.exists(abs_path):
            return jsonify({"error": "File not found"}), 404
        # Serve the file directly
        from flask import send_file
        return send_file(abs_path, as_attachment=False)
    except Exception as e:
        return jsonify({"error": f"Failed to serve file: {e}"}), 500

# Removed malformed /process_video endpoint which was causing syntax errors.

# Serve outputs directory as static
@app.route("/outputs/<path:filename>")
def serve_output(filename):
    return send_from_directory("outputs", filename)

# ========= 5. RUN SERVER ==========
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)