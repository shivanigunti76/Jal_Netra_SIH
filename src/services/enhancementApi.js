import axios from 'axios';

const API_BASE = process.env.REACT_APP_API_URL || 'http://127.0.0.1:5000';

export async function enhanceDetectImage(formData) {
  // Add username from localStorage if not already present
  const user = JSON.parse(localStorage.getItem('user') || '{}');
  if (user.username && !formData.has('username')) {
    formData.append('username', user.username);
  }
  
  const res = await fetch('http://127.0.0.1:5000/enhance_detect', {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) throw new Error('enhance_detect failed');
  return res.json();
}

export async function enhanceDetectVideo(formData) {
  // Add username from localStorage if not already present
  const user = JSON.parse(localStorage.getItem('user') || '{}');
  if (user.username && !formData.has('username')) {
    formData.append('username', user.username);
  }
  
  const res = await fetch('http://127.0.0.1:5000/enhance_detect_video', {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) throw new Error('enhance_detect_video failed');
  return res.json();
}

export async function enhanceImageOnly(formData) {
  // Add username from localStorage if not already present
  const user = JSON.parse(localStorage.getItem('user') || '{}');
  if (user.username && !formData.has('username')) {
    formData.append('username', user.username);
  }
  
  const res = await fetch('http://127.0.0.1:5000/enhance', {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) throw new Error('enhance failed');
  return res.json();
}

export async function enhanceImage(file) {
  const formData = new FormData();
  formData.append('image', file);
  
  // Add username from localStorage
  const user = JSON.parse(localStorage.getItem('user') || '{}');
  if (user.username) {
    formData.append('username', user.username);
  }

  // Flask app exposes /enhance (no /api prefix)
  const url = `${API_BASE}/enhance`;
  const response = await axios.post(url, formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });

  // Expect JSON: { image: dataUrl, metrics: { psnr, ssim, uqi }, file }
  return response.data;
}

export async function enhanceVideo(file) {
  const formData = new FormData();
  formData.append('video', file);
  
  // Add username from localStorage
  const user = JSON.parse(localStorage.getItem('user') || '{}');
  if (user.username) {
    formData.append('username', user.username);
  }

  const url = `${API_BASE}/enhance_video`;
  const response = await axios.post(url, formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });
  return response.data; // { video_url, video_file, metrics }
}

export async function apiHealth() {
  const url = `${API_BASE}/health`;
  const res = await axios.get(url);
  return res.data;
}
