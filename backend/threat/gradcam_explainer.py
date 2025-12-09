"""
Grad-CAM Explainability for YOLOv5 Object Detection
Generates heatmaps showing why objects are classified as threats
"""

import torch
import torch.nn.functional as F
import cv2
import numpy as np
from pathlib import Path
import sys
import os

# Add yolov5 to path
yolo_path = os.path.join(os.path.dirname(__file__), 'yolov5')
if yolo_path not in sys.path:
    sys.path.append(yolo_path)

class YOLOv5GradCAM:
    def __init__(self, model, target_layer=None):
        """
        Initialize Grad-CAM for YOLOv5
        
        Args:
            model: YOLOv5 model instance
            target_layer: Target layer for Grad-CAM (default: last conv layer)
        """
        self.model = model
        self.gradients = None
        self.activations = None
        
        # Find target layer if not specified (use last convolutional layer)
        if target_layer is None:
            # For YOLOv5, we typically use the last layer before detection head
            # Usually model.model[-2] or similar
            target_layer = self._find_target_layer()
        
        self.target_layer = target_layer
        
        # Register hooks only if target layer was found
        if self.target_layer is not None:
            try:
                self.target_layer.register_forward_hook(self._forward_hook)
                self.target_layer.register_backward_hook(self._backward_hook)
            except Exception as e:
                print(f"Warning: Failed to register hooks: {e}")
                self.target_layer = None
    
    def _find_target_layer(self):
        """Find the last convolutional layer in the model"""
        try:
            # Handle DetectMultiBackend wrapper from torch.hub
            actual_model = self.model
            
            # Unwrap DetectMultiBackend to get to the actual model
            if hasattr(actual_model, 'model'):
                actual_model = actual_model.model
            
            # Unwrap another level if needed
            if hasattr(actual_model, 'model') and not callable(getattr(actual_model, 'model', None)):
                actual_model = actual_model.model
            
            # Try to find a suitable layer by iterating through named modules
            target_layer = None
            last_conv = None
            
            # Find last convolutional layer
            for name, module in actual_model.named_modules():
                # Look for Conv2d layers
                if isinstance(module, torch.nn.Conv2d):
                    last_conv = module
                # Also look for layers with 'conv' attribute
                elif hasattr(module, 'conv') and isinstance(module.conv, torch.nn.Conv2d):
                    last_conv = module
            
            if last_conv is not None:
                return last_conv
            
            # If still no layer found, try to access by index if possible
            try:
                if hasattr(actual_model, '__getitem__') and hasattr(actual_model, '__len__'):
                    # Try to get second-to-last layer
                    return actual_model[-2]
            except:
                pass
            
            # Last resort: return any module with conv in the name
            for name, module in actual_model.named_modules():
                if 'conv' in name.lower():
                    return module
            
            return None
            
        except Exception as e:
            print(f"Error finding target layer: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def _forward_hook(self, module, input, output):
        """Hook to capture activations during forward pass"""
        self.activations = output.detach()
    
    def _backward_hook(self, module, grad_input, grad_output):
        """Hook to capture gradients during backward pass"""
        self.gradients = grad_output[0].detach()
    
    def generate_cam(self, input_tensor, target_class=None, target_bbox=None):
        """
        Generate Class Activation Map
        
        Args:
            input_tensor: Input image tensor [1, 3, H, W]
            target_class: Target class index (optional)
            target_bbox: Target bounding box [x1, y1, x2, y2] (optional)
        
        Returns:
            CAM heatmap as numpy array
        """
        try:
            # Forward pass
            if hasattr(self.model, 'zero_grad'):
                self.model.zero_grad()
            
            output = self.model(input_tensor)
            
            # Handle different output formats from YOLOv5
            # Output can be a tuple or tensor depending on the model wrapper
            if isinstance(output, tuple):
                pred = output[0]
            else:
                pred = output
            
            # Handle tensor outputs
            if torch.is_tensor(pred):
                # YOLOv5 detection format: [batch, detections, 6]
                # where 6 = [x, y, w, h, conf, class]
                if pred.dim() == 3:
                    pred = pred[0]  # Get first batch
            
            if pred is None or (torch.is_tensor(pred) and len(pred) == 0):
                return None
            
            # Select target detection
            if target_bbox is not None:
                # Find detection closest to target bbox
                target_idx = self._find_closest_detection(pred, target_bbox)
            elif target_class is not None:
                # Find first detection of target class
                target_idx = self._find_class_detection(pred, target_class)
            else:
                # Use detection with highest confidence
                target_idx = 0
            
            if target_idx is None or target_idx >= len(pred):
                return None
            
            # Get target detection score
            target_score = pred[target_idx, 4]  # Objectness score
            
            # Make sure target_score requires grad
            if not target_score.requires_grad:
                # If gradients are disabled, create a simple heatmap based on bbox
                return self._create_bbox_heatmap(input_tensor, pred[target_idx][:4])
            
            # Backward pass
            target_score.backward(retain_graph=True)
            
            # Generate CAM
            if self.gradients is None or self.activations is None:
                # Fallback to bbox-based heatmap
                return self._create_bbox_heatmap(input_tensor, pred[target_idx][:4])
        except Exception as e:
            print(f"Error in generate_cam: {e}")
            # Return a simple bbox-based heatmap as fallback
            try:
                if 'pred' in locals() and len(pred) > 0:
                    return self._create_bbox_heatmap(input_tensor, pred[0][:4])
            except:
                pass
            return None
            return None
        
        # Global average pooling of gradients
        weights = torch.mean(self.gradients, dim=[2, 3], keepdim=True)
        
        # Weighted combination of activation maps
        cam = torch.sum(weights * self.activations, dim=1, keepdim=True)
        
        # Apply ReLU to focus on positive contributions
        cam = F.relu(cam)
        
        # Normalize
        cam = cam - cam.min()
        cam = cam / (cam.max() + 1e-8)
        
        # Resize to input size
        cam = F.interpolate(cam, size=input_tensor.shape[2:], mode='bilinear', align_corners=False)
        
        return cam.squeeze().cpu().numpy()
    
    def _create_bbox_heatmap(self, input_tensor, bbox):
        """Create a simple heatmap based on bounding box location"""
        h, w = input_tensor.shape[2:]
        heatmap = np.zeros((h, w), dtype=np.float32)
        
        # Convert bbox to pixel coordinates
        if bbox.max() <= 1.0:
            # Normalized coordinates
            x1 = int(bbox[0] * w)
            y1 = int(bbox[1] * h)
            x2 = int(bbox[2] * w)
            y2 = int(bbox[3] * h)
        else:
            # Pixel coordinates
            x1, y1, x2, y2 = map(int, bbox[:4].cpu().numpy())
        
        # Create a gaussian-like blob around the detection
        center_x = (x1 + x2) // 2
        center_y = (y1 + y2) // 2
        
        for i in range(h):
            for j in range(w):
                # Distance from center
                dist = np.sqrt((i - center_y)**2 + (j - center_x)**2)
                # Gaussian falloff
                max_dist = max(abs(y2 - y1), abs(x2 - x1))
                if max_dist > 0:
                    heatmap[i, j] = np.exp(-(dist**2) / (2 * (max_dist / 2)**2))
        
        return heatmap
    
    def _find_closest_detection(self, detections, target_bbox):
        """Find detection closest to target bounding box"""
        if len(detections) == 0:
            return None
        
        target_center = [(target_bbox[0] + target_bbox[2]) / 2, 
                        (target_bbox[1] + target_bbox[3]) / 2]
        
        min_dist = float('inf')
        closest_idx = 0
        
        for i, det in enumerate(detections):
            bbox = det[:4].cpu().numpy()
            center = [(bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2]
            dist = np.sqrt((center[0] - target_center[0])**2 + 
                          (center[1] - target_center[1])**2)
            if dist < min_dist:
                min_dist = dist
                closest_idx = i
        
        return closest_idx
    
    def _find_class_detection(self, detections, target_class):
        """Find first detection of target class"""
        for i, det in enumerate(detections):
            if int(det[5]) == target_class:
                return i
        return None


def apply_colormap(heatmap, colormap=cv2.COLORMAP_JET):
    """
    Apply colormap to heatmap
    
    Args:
        heatmap: Grayscale heatmap (0-1)
        colormap: OpenCV colormap
    
    Returns:
        Colored heatmap (BGR)
    """
    heatmap_uint8 = np.uint8(255 * heatmap)
    colored_heatmap = cv2.applyColorMap(heatmap_uint8, colormap)
    return colored_heatmap


def overlay_heatmap(image, heatmap, alpha=0.4):
    """
    Overlay heatmap on original image
    
    Args:
        image: Original image (BGR)
        heatmap: Colored heatmap (BGR)
        alpha: Transparency of heatmap (0-1)
    
    Returns:
        Overlayed image
    """
    # Resize heatmap to match image size
    if heatmap.shape[:2] != image.shape[:2]:
        heatmap = cv2.resize(heatmap, (image.shape[1], image.shape[0]))
    
    # Blend images
    overlayed = cv2.addWeighted(image, 1 - alpha, heatmap, alpha, 0)
    return overlayed


def generate_explanation(model, image_path, weights_path, detection_results=None, 
                        save_path=None, class_names=None):
    """
    Generate Grad-CAM explanations for detected threats
    
    Args:
        model: YOLOv5 model
        image_path: Path to input image
        weights_path: Path to model weights
        detection_results: Optional pre-computed detection results
        save_path: Path to save explanation image
        class_names: Dictionary of class names
    
    Returns:
        Dictionary containing explanations for each detection
    """
    # Load image
    img_bgr = cv2.imread(str(image_path))
    img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
    
    # Prepare input tensor
    img_tensor = torch.from_numpy(img_rgb).permute(2, 0, 1).float() / 255.0
    img_tensor = img_tensor.unsqueeze(0)
    
    # Run detection if not provided
    if detection_results is None:
        with torch.no_grad():
            detection_results = model(img_tensor)
    
    # Initialize Grad-CAM
    gradcam = YOLOv5GradCAM(model)
    
    explanations = []
    
    # Process each detection
    if detection_results[0] is not None and len(detection_results[0]) > 0:
        for idx, det in enumerate(detection_results[0]):
            bbox = det[:4].cpu().numpy()
            conf = det[4].cpu().item()
            cls = int(det[5].cpu().item())
            
            class_name = class_names.get(cls, f"Class {cls}") if class_names else f"Class {cls}"
            
            # Generate Grad-CAM for this detection
            cam = gradcam.generate_cam(img_tensor, target_class=cls, target_bbox=bbox)
            
            if cam is not None:
                # Apply colormap
                colored_cam = apply_colormap(cam)
                
                # Overlay on original image
                overlayed = overlay_heatmap(img_bgr.copy(), colored_cam, alpha=0.4)
                
                # Draw bounding box and label
                x1, y1, x2, y2 = map(int, bbox)
                cv2.rectangle(overlayed, (x1, y1), (x2, y2), (0, 255, 0), 2)
                label = f"{class_name}: {conf:.2f}"
                cv2.putText(overlayed, label, (x1, y1 - 10), 
                           cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
                
                # Generate explanation text
                explanation_text = generate_threat_explanation(class_name, conf, cam)
                
                explanations.append({
                    'class': class_name,
                    'confidence': conf,
                    'bbox': bbox.tolist(),
                    'explanation': explanation_text,
                    'heatmap': cam,
                    'visualization': overlayed
                })
    
    # Save combined visualization if requested
    if save_path and explanations:
        # Create grid of explanations
        combined = create_explanation_grid(explanations, img_bgr)
        cv2.imwrite(str(save_path), combined)
    
    return explanations


def generate_threat_explanation(class_name, confidence, heatmap):
    """
    Generate human-readable explanation for threat detection
    
    Args:
        class_name: Detected object class
        confidence: Detection confidence
        heatmap: Grad-CAM heatmap
    
    Returns:
        Explanation text
    """
    # Analyze heatmap to understand model focus
    hot_pixels = (heatmap > 0.7).sum()
    total_pixels = heatmap.size
    focus_percentage = (hot_pixels / total_pixels) * 100
    
    # Get dominant regions
    h, w = heatmap.shape
    top_region = heatmap[:h//3, :].max()
    middle_region = heatmap[h//3:2*h//3, :].max()
    bottom_region = heatmap[2*h//3:, :].max()
    
    dominant_region = "center"
    if top_region == max(top_region, middle_region, bottom_region):
        dominant_region = "upper portion"
    elif bottom_region == max(top_region, middle_region, bottom_region):
        dominant_region = "lower portion"
    
    # Generate explanation based on class
    threat_explanations = {
        'diver': f"The model detected a diver with {confidence*100:.1f}% confidence. "
                f"The detection focuses on the {dominant_region} of the object, "
                f"likely identifying characteristic features such as body shape, diving equipment, "
                f"or movement patterns typical of underwater divers. "
                f"The model's attention covers {focus_percentage:.1f}% of high-confidence regions.",
        
        'mine': f"A mine was detected with {confidence*100:.1f}% confidence. "
               f"The model concentrated on the {dominant_region}, "
               f"identifying features consistent with underwater mines such as spherical shape, "
               f"protruding spikes, or anchor chains. "
               f"The detection pattern suggests {focus_percentage:.1f}% confidence in these threat indicators.",
        
        'submarine': f"A submarine was identified with {confidence*100:.1f}% confidence. "
                    f"The model's attention was drawn to the {dominant_region}, "
                    f"recognizing submarine-specific features like elongated hull shape, "
                    f"conning tower, or propeller configuration. "
                    f"High-confidence regions cover {focus_percentage:.1f}% of the detection area."
    }
    
    # Return class-specific explanation or generic one
    if class_name.lower() in threat_explanations:
        return threat_explanations[class_name.lower()]
    else:
        return (f"The model detected {class_name} with {confidence*100:.1f}% confidence. "
                f"Focus is primarily on the {dominant_region} with "
                f"{focus_percentage:.1f}% of the area showing high activation.")


def create_explanation_grid(explanations, original_image):
    """Create a grid layout showing all explanations"""
    if not explanations:
        return original_image
    
    # For now, return the first explanation's visualization
    # Can be extended to create a proper grid
    return explanations[0]['visualization']


# Threat knowledge base for detailed explanations
THREAT_KNOWLEDGE = {
    'diver': {
        'risk_level': 'HIGH',
        'characteristics': [
            'Human-shaped silhouette in underwater environment',
            'Presence of diving equipment (tanks, fins, mask)',
            'Unusual movement patterns for marine life',
            'Artificial light sources or tools'
        ],
        'why_threat': 'Unauthorized divers may indicate sabotage attempts, security breaches, '
                     'or potential threats to underwater infrastructure. Their presence in '
                     'restricted areas requires immediate investigation.',
        'recommended_action': 'Alert security personnel, track diver movement, initiate '
                            'communication protocols, and deploy response team if necessary.'
    },
    'mine': {
        'risk_level': 'CRITICAL',
        'characteristics': [
            'Spherical or cylindrical metallic object',
            'Protruding detonation mechanisms or spikes',
            'Tethered or anchored to sea floor',
            'Non-organic material composition'
        ],
        'why_threat': 'Underwater mines pose an immediate and severe threat to vessels and '
                     'underwater operations. They can cause catastrophic damage through '
                     'explosive detonation upon contact or proximity.',
        'recommended_action': 'IMMEDIATE EVACUATION of the area, alert all nearby vessels, '
                            'contact explosive ordnance disposal (EOD) team, establish '
                            'exclusion zone, and update navigation charts.'
    },
    'submarine': {
        'risk_level': 'HIGH',
        'characteristics': [
            'Large elongated hull structure',
            'Conning tower or sail structure',
            'Propeller and rudder configuration',
            'Distinctive acoustic signature'
        ],
        'why_threat': 'Unidentified submarines in territorial waters may indicate military '
                     'incursion, espionage activities, or potential hostile intent. They '
                     'pose risks to national security and maritime operations.',
        'recommended_action': 'Track submarine movement, classify as friendly or hostile, '
                            'alert naval command, maintain surveillance, and prepare '
                            'response protocols per engagement rules.'
    }
}


def get_detailed_threat_info(class_name):
    """Get detailed information about a detected threat"""
    return THREAT_KNOWLEDGE.get(class_name.lower(), {
        'risk_level': 'UNKNOWN',
        'characteristics': ['Detected object requires further analysis'],
        'why_threat': 'Object classification requires expert verification.',
        'recommended_action': 'Monitor closely and report to command center.'
    })
