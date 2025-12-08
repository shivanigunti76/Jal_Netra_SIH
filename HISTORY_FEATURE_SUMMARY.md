# History/Logs Feature Implementation Summary

## Overview
Implemented a comprehensive history logging system for tracking all user operations (image/video enhancement and threat detection) in MongoDB.

## Database Collections

### 1. `detection_logs`
Stores all threat detection operations by all users.

**Schema:**
```javascript
{
  username: String,
  image_name: String,
  detections: Array<String>,  // e.g., ["threat_detected"]
  confidence_scores: Array<Number>,  // e.g., [0.85, 0.92]
  timestamp: DateTime
}
```

**Indexes:** 
- `username` (ascending)
- `timestamp` (descending)

### 2. `enhancement_logs`
Stores all image/video enhancement operations by all users.

**Schema:**
```javascript
{
  username: String,
  image_name: String,
  operation_type: String,  // "enhance", "enhance_then_detect", "enhance_video", "enhance_detect_video"
  metrics: {
    psnr: Number,
    ssim: Number,
    uqi: Number
  },
  timestamp: DateTime
}
```

**Indexes:**
- `username` (ascending)
- `timestamp` (descending)

## API Endpoints

### History Retrieval

#### `GET /history/detection/<username>`
Retrieves detection history for a specific user.

**Query Parameters:**
- `limit` (optional): Number of records to return (default: 50)
- `skip` (optional): Number of records to skip for pagination (default: 0)

**Response:**
```json
{
  "username": "john_doe",
  "total": 25,
  "logs": [
    {
      "image_name": "underwater_1.jpg",
      "detections": ["threat_detected"],
      "confidence_scores": [0.85],
      "timestamp": "2024-01-15T10:30:00Z"
    },
    ...
  ]
}
```

#### `GET /history/enhancement/<username>`
Retrieves enhancement history for a specific user.

**Query Parameters:**
- `limit` (optional): Number of records to return (default: 50)
- `skip` (optional): Number of records to skip for pagination (default: 0)

**Response:**
```json
{
  "username": "john_doe",
  "total": 42,
  "logs": [
    {
      "image_name": "underwater_1.jpg",
      "operation_type": "enhance_then_detect",
      "metrics": {
        "psnr": 25.3,
        "ssim": 0.85,
        "uqi": 0.78
      },
      "timestamp": "2024-01-15T10:30:00Z"
    },
    ...
  ]
}
```

## Modified Endpoints (Logging Integration)

All image and video processing endpoints now accept a `username` parameter and log activities:

### 1. `/enhance` (POST)
- **Added:** `username` parameter extraction from `request.form`
- **Logs:** Enhancement metrics after processing completes

### 2. `/enhance_detect` (POST)
- **Added:** `username` parameter extraction
- **Logs:** Both enhancement metrics AND detection results

### 3. `/enhance_video` (POST)
- **Added:** `username` parameter extraction
- **Logs:** Video enhancement metrics (averaged across all frames)

### 4. `/enhance_detect_video` (POST)
- **Added:** `username` parameter extraction
- **Logs:** Both video enhancement metrics AND detection results

## Helper Functions

### `log_detection(username, image_name, detections, confidence_scores)`
Asynchronously logs detection operations to MongoDB.

**Parameters:**
- `username`: User who performed the detection
- `image_name`: Name of the processed file
- `detections`: List of detected objects/threats
- `confidence_scores`: Confidence scores for each detection

### `log_enhancement(username, image_name, operation_type, metrics=None)`
Asynchronously logs enhancement operations to MongoDB.

**Parameters:**
- `username`: User who performed the enhancement
- `image_name`: Name of the processed file
- `operation_type`: Type of operation (enhance, enhance_then_detect, etc.)
- `metrics`: Dictionary containing PSNR, SSIM, UQI values

## Frontend Integration (TODO)

To complete the implementation, update frontend components to:

1. **Pass username in requests:**
```javascript
const formData = new FormData();
formData.append('image', file);
formData.append('username', user.username); // Add this line
```

2. **Create history display pages:**
   - `DetectionHistoryPage.jsx` - Display detection logs
   - `EnhancementHistoryPage.jsx` - Display enhancement logs
   - Add navigation links in `Navigation.jsx`

3. **Fetch and display history:**
```javascript
const fetchHistory = async () => {
  const user = JSON.parse(localStorage.getItem('user'));
  const response = await fetch(`http://localhost:5000/history/detection/${user.username}`);
  const data = await response.json();
  // Display data.logs in a table/card layout
};
```

## Example Usage

### Backend (Already Implemented)
```python
# In /enhance endpoint
username = request.form.get('username', 'anonymous')
# ... process image ...
log_enhancement(
    username=username,
    image_name=filename,
    operation_type="enhance",
    metrics={"psnr": 25.3, "ssim": 0.85, "uqi": 0.78}
)
```

### Frontend (To Be Implemented)
```javascript
// In ImageEnhancementPage.jsx
const handleEnhance = async () => {
  const user = JSON.parse(localStorage.getItem('user'));
  const formData = new FormData();
  formData.append('image', selectedFile);
  formData.append('username', user.username);
  
  const response = await fetch('http://localhost:5000/enhance', {
    method: 'POST',
    body: formData
  });
  // Handle response...
};
```

## Testing

### Test Detection History
```bash
curl http://localhost:5000/history/detection/john_doe?limit=10&skip=0
```

### Test Enhancement History
```bash
curl http://localhost:5000/history/enhancement/john_doe?limit=10&skip=0
```

## Next Steps

1. ✅ Backend history logging - **COMPLETED**
2. ⏳ Update frontend forms to send username parameter
3. ⏳ Create history display UI pages
4. ⏳ Add navigation links to history pages
5. ⏳ Test end-to-end flow with real user operations

## Notes

- Logs are stored per user but in shared collections for efficiency
- Pagination is supported for large history sets
- Timestamps are stored in ISO 8601 format
- All logging is asynchronous to avoid blocking API responses
- Anonymous users are logged as "anonymous" if username is not provided
