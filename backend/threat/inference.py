"""
YOLOv5 Underwater Object Detection - Inference Script
Detects: Divers, Mines, Submarines
"""

import torch
import cv2
import json
import argparse
from pathlib import Path, PosixPath, WindowsPath
from datetime import datetime
import pathlib
import platform

# FIX FOR WINDOWS: Handle PosixPath compatibility
if platform.system() == 'Windows':
    pathlib.PosixPath = pathlib.WindowsPath

class UnderwaterDetector:
    def __init__(self, weights_path='weights/best.pt', conf_threshold=0.25, iou_threshold=0.45):
        """
        Initialize the underwater object detector
        
        Args:
            weights_path: Path to your trained model (best.pt)
            conf_threshold: Confidence threshold (0-1)
            iou_threshold: IoU threshold for NMS
        """
        print(f"Loading model from: {weights_path}")
        
        # Load with force_reload and trust_repo to avoid caching issues
        self.model = torch.hub.load('ultralytics/yolov5', 'custom', 
                                    path=weights_path, 
                                    force_reload=True,
                                    trust_repo=True)
        self.model.conf = conf_threshold
        self.model.iou = iou_threshold
        print(f"✅ Model loaded successfully!")
        print(f"   Confidence threshold: {conf_threshold}")
        print(f"   IoU threshold: {iou_threshold}")
        print(f"   Classes: {self.model.names}")
    
    def detect_image(self, image_path, save_results=True, show_results=True):
        """
        Detect objects in a single image
        
        Args:
            image_path: Path to input image
            save_results: Save annotated image
            show_results: Display results
        
        Returns:
            Detection results
        """
        print(f"\n🔍 Processing: {image_path}")
        
        # Run detection
        results = self.model(image_path)
        
        # Get detections
        detections = results.pandas().xyxy[0]
        
        # Print summary
        print(f"   Found {len(detections)} objects:")
        class_counts = detections['name'].value_counts()
        for cls, count in class_counts.items():
            print(f"   - {cls}: {count}")
        
        # Print detailed detections
        for idx, row in detections.iterrows():
            print(f"      {row['name']} (conf: {row['confidence']:.2f})")
        
        # Save results
        if save_results:
            save_dir = 'runs/detect'
            results.save(save_dir=save_dir)
            print(f"   💾 Saved to: {save_dir}")
        
        # Show results
        if show_results:
            results.show()
        
        return results
    
    def detect_batch(self, folder_path, save_results=True):
        """
        Detect objects in all images in a folder
        
        Args:
            folder_path: Path to folder containing images
            save_results: Save annotated images
        
        Returns:
            List of results for each image
        """
        folder = Path(folder_path)
        images = list(folder.glob('*.jpg')) + list(folder.glob('*.png')) + list(folder.glob('*.jpeg'))
        
        print(f"\n📁 Processing {len(images)} images from: {folder_path}")
        
        all_results = []
        for img in images:
            print(f"\n🔍 Processing: {img.name}")
            results = self.model(str(img))
            
            # Get detections
            detections = results.pandas().xyxy[0]
            print(f"   Found {len(detections)} objects")
            
            all_results.append(results)
        
        # Save all results
        if save_results:
            save_dir = 'runs/detect/batch'
            for results in all_results:
                results.save(save_dir=save_dir)
            print(f"\n✅ All results saved to: {save_dir}")
        
        return all_results
    
    def detect_video(self, video_path, save_results=True, display=False):
        """
        Detect objects in a video
        
        Args:
            video_path: Path to input video
            save_results: Save output video
            display: Display video while processing
        
        Returns:
            Detection results
        """
        print(f"\n🎥 Processing video: {video_path}")
        
        cap = cv2.VideoCapture(video_path)
        fps = int(cap.get(cv2.CAP_PROP_FPS))
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        
        print(f"   Resolution: {width}x{height}")
        print(f"   FPS: {fps}")
        print(f"   Total frames: {total_frames}")
        
        # Setup video writer
        if save_results:
            output_path = f"runs/detect/video_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
            fourcc = cv2.VideoWriter_fourcc(*'mp4v')
            out = cv2.VideoWriter(output_path, fourcc, fps, (width, height))
        
        frame_count = 0
        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                break
            
            frame_count += 1
            
            # Run detection
            results = self.model(frame)
            
            # Render results on frame
            rendered = results.render()[0]
            
            # Save frame
            if save_results:
                out.write(rendered)
            
            # Display frame
            if display:
                cv2.imshow('Detection', rendered)
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break
            
            # Progress
            if frame_count % 30 == 0:
                print(f"   Processed {frame_count}/{total_frames} frames ({frame_count/total_frames*100:.1f}%)")
        
        cap.release()
        if save_results:
            out.release()
            print(f"\n✅ Video saved to: {output_path}")
        if display:
            cv2.destroyAllWindows()
    
    def detect_webcam(self):
        """
        Real-time detection from webcam
        Press 'q' to quit
        """
        print("\n📹 Starting webcam detection...")
        print("   Press 'q' to quit")
        
        cap = cv2.VideoCapture(0)
        
        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                break
            
            # Run detection
            results = self.model(frame)
            
            # Render results
            rendered = results.render()[0]
            
            # Display
            cv2.imshow('Webcam Detection', rendered)
            
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
        
        cap.release()
        cv2.destroyAllWindows()
        print("✅ Webcam detection stopped")
    
    def export_detections_json(self, image_path, output_json='detections.json'):
        """
        Export detections to JSON file
        
        Args:
            image_path: Path to input image
            output_json: Path to output JSON file
        """
        results = self.model(image_path)
        detections_list = []
        
        for result in results.pandas().xyxy:
            for idx, row in result.iterrows():
                detection = {
                    'class': row['name'],
                    'confidence': float(row['confidence']),
                    'bbox': {
                        'xmin': float(row['xmin']),
                        'ymin': float(row['ymin']),
                        'xmax': float(row['xmax']),
                        'ymax': float(row['ymax'])
                    }
                }
                detections_list.append(detection)
        
        # Save to JSON
        with open(output_json, 'w') as f:
            json.dump({'image': str(image_path), 'detections': detections_list}, f, indent=2)
        
        print(f"✅ Exported {len(detections_list)} detections to: {output_json}")
        return detections_list


def main():
    parser = argparse.ArgumentParser(description='YOLOv5 Underwater Object Detection')
    parser.add_argument('--weights', type=str, default='weights/best.pt', 
                        help='Path to model weights')
    parser.add_argument('--source', type=str, required=True, 
                        help='Image/video/folder path or 0 for webcam')
    parser.add_argument('--conf', type=float, default=0.25, 
                        help='Confidence threshold')
    parser.add_argument('--iou', type=float, default=0.45, 
                        help='IoU threshold')
    parser.add_argument('--save', action='store_true', 
                        help='Save results')
    parser.add_argument('--show', action='store_true', 
                        help='Show results')
    parser.add_argument('--json', action='store_true', 
                        help='Export to JSON')
    
    args = parser.parse_args()
    
    # Initialize detector
    detector = UnderwaterDetector(
        weights_path=args.weights,
        conf_threshold=args.conf,
        iou_threshold=args.iou
    )
    
    # Determine source type
    source = args.source
    
    if source == '0':
        # Webcam
        detector.detect_webcam()
    elif Path(source).is_file():
        # Check if video or image
        if source.endswith(('.mp4', '.avi', '.mov', '.mkv')):
            detector.detect_video(source, save_results=args.save, display=args.show)
        else:
            detector.detect_image(source, save_results=args.save, show_results=args.show)
            if args.json:
                detector.export_detections_json(source)
    elif Path(source).is_dir():
        # Folder of images
        detector.detect_batch(source, save_results=args.save)
    else:
        print(f"❌ Invalid source: {source}")


if __name__ == '__main__':
    # Example usage without command line args
    # Uncomment one of these:
    
    # Initialize detector
    detector = UnderwaterDetector(weights_path='weights/best.pt', conf_threshold=0.25)
    
    # Example 1: Single image
    # detector.detect_image('test_images/image.jpg', save_results=True, show_results=True)
    
    # Example 2: Batch images
    # detector.detect_batch('test_images/', save_results=True)
    
    # Example 3: Video
    detector.detect_video('test_images/video.mp4', save_results=True, display=False)
    
    # Example 4: Webcam
    # detector.detect_webcam()
    
    # Example 5: Export to JSON
    # detector.export_detections_json('test_images/image.jpg', 'output.json')
    
    # Or run with command line arguments
    main()