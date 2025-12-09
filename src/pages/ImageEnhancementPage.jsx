import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { Upload, CheckCircle } from 'lucide-react';
import Navigation from '../components/Navigation';
import { useTheme } from '../contexts/ThemeContext';
import { useNavigate } from 'react-router-dom';

const ImageEnhancementPage = () => {
  const { theme } = useTheme();
  const navigate = useNavigate();
  const [selectedImage, setSelectedImage] = useState(null); // can be image dataURL or video object URL
  const [selectedFile, setSelectedFile] = useState(null);
  const [isVideo, setIsVideo] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [processingSteps, setProcessingSteps] = useState([
    { id: '1', name: 'Uploaded File', status: 'pending' },
    { id: '2', name: 'Processing', status: 'pending' },
    { id: '3', name: 'Enhancement', status: 'pending' },
    { id: '4', name: 'Completed', status: 'pending' }
  ]);
  const [result, setResult] = useState(null);

  const setStepStatus = (id, status) => {
    setProcessingSteps(prev => prev.map(s => (s.id === id ? { ...s, status } : s)));
  };

  const handleImageUpload = (event) => {
    const file = event.target.files?.[0];
    if (!file) return;

    if (file.type && file.type.startsWith('video')) {
      const url = URL.createObjectURL(file);
      setSelectedImage(url);
      setIsVideo(true);
    } else {
      const reader = new FileReader();
      reader.onload = (e) => setSelectedImage(e.target?.result);
      reader.readAsDataURL(file);
      setIsVideo(false);
    }
    setSelectedFile(file);

    setProcessingSteps([
      { id: '1', name: 'Uploaded File', status: 'completed' },
      { id: '2', name: 'Processing', status: 'pending' },
      { id: '3', name: 'Enhancement', status: 'pending' },
      { id: '4', name: 'Completed', status: 'pending' }
    ]);
  };

  const handleEnhancement = async () => {
    if (!selectedFile) return;

    setIsProcessing(true);
    setResult(null);

    setProcessingSteps([
      { id: '1', name: 'Uploaded File', status: 'completed' },
      { id: '2', name: 'Processing', status: 'active' },
      { id: '3', name: 'Enhancement', status: 'pending' },
      { id: '4', name: 'Completed', status: 'pending' }
    ]);

    try {
      let enhancedData = null;

      if (isVideo) {
        const { enhanceVideo } = await import('../services/enhancementApi');
        enhancedData = await enhanceVideo(selectedFile);
      } else {
        const { enhanceImage } = await import('../services/enhancementApi');
        enhancedData = await enhanceImage(selectedFile);
      }

      setStepStatus('2', 'completed');
      setStepStatus('3', 'active');

      if (isVideo) {
        const base = process.env.REACT_APP_API_BASE || 'http://127.0.0.1:5000';
        setResult({
          isVideo: true,
          originalVideo: selectedImage,
          enhancedVideo: enhancedData?.video_file
            ? `${base}${enhancedData.video_file}`
            : selectedImage,
          metrics: {
            ssim: enhancedData?.metrics?.ssim ?? 0.0,
            uqim: enhancedData?.metrics?.uqi ?? 0.0,
            psnr: enhancedData?.metrics?.psnr ?? 0.0,
            uciqe: enhancedData?.metrics?.uciqe,
            niqe: enhancedData?.metrics?.niqe,
          }
        });
      } else {
        const annotatedImg = enhancedData?.annotated_image || null;
        setResult({
          isVideo: false,
          originalImage: selectedImage,
          enhancedImage: enhancedData?.image || selectedImage,
          annotatedImage: annotatedImg,
          metrics: {
            ssim: enhancedData?.metrics?.ssim ?? 0.0,
            uqim: enhancedData?.metrics?.uqi ?? 0.0,
            psnr: enhancedData?.metrics?.psnr ?? 0.0,
            uciqe: enhancedData?.metrics?.uciqe,
            niqe: enhancedData?.metrics?.niqe,
          }
        });
      }

      setStepStatus('3', 'completed');
      setStepStatus('4', 'completed');

    } catch (e) {
      console.error('Enhancement failed', e);
      setProcessingSteps([
        { id: '1', name: 'Uploaded File', status: 'completed' },
        { id: '2', name: 'Processing', status: 'pending' },
        { id: '3', name: 'Enhancement', status: 'pending' },
        { id: '4', name: 'Completed', status: 'pending' }
      ]);
    } finally {
      setIsProcessing(false);
      setTimeout(() => {
        const el = document.getElementById('enhancement-results');
        if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }, 200);
    }
  };

  const getStepStatus = (status) => {
    switch (status) {
      case 'completed':
        return 'text-green-400 border-green-400 bg-green-400/10';
      case 'active':
        return 'text-cyan-400 border-cyan-400 bg-cyan-400/10';
      default:
        return theme === 'dark'
          ? 'text-slate-500 border-slate-600 bg-slate-800/50'
          : 'text-slate-400 border-slate-300 bg-slate-50';
    }
  };

  return (
    <div className={`min-h-screen ${theme === 'dark' ? 'bg-slate-900' : 'bg-gray-50'}`}>
      <Navigation />
      
      <div className="max-w-7xl mx-auto px-4 py-8">
        {/* Header */}
        <motion.div
          className="text-center mb-8"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6 }}
        >
          <h1 className={`text-title font-bold mb-4 ${
            theme === 'dark' 
              ? 'text-cyan-100 text-glow' 
              : 'text-slate-900'
          }`}>
            Media Enhancement
          </h1>
          <p className={`${
            theme === 'dark' ? 'text-cyan-200/70' : 'text-slate-600'
          }`}>
            Advanced underwater image processing and enhancement
          </p>
        </motion.div>

        <div className="grid lg:grid-cols-2 gap-8 mt-16">
          {/* Upload Area */}
          <motion.div
            initial={{ opacity: 0, x: -20 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.2, duration: 0.6 }}
          >
            <div className="underwater-card p-6 opacity-90">
              <h2 className={`text-xl font-semibold mb-4 ${
                theme === 'dark' ? 'text-cyan-100' : 'text-slate-800'
              }`}>File Upload</h2>
              
              <div className="flex-1 flex flex-col justify-center h-full">
                <div className={`border-2 border-dashed rounded-lg p-8 text-center transition-colors cursor-pointer flex flex-col items-center justify-center min-h-[300px] ${
                  theme === 'dark'
                    ? 'border-cyan-500/30 hover:border-cyan-400/50'
                    : 'border-slate-300 hover:border-blue-400'
                }`} onClick={() => document.querySelector('input[type="file"]').click()}>
                  <Upload className={`mx-auto mb-3 ${
                    theme === 'dark' ? 'text-cyan-400' : 'text-slate-500'
                  }`} size={32} />
                  <p className={`mb-2 text-sm ${
                    theme === 'dark' ? 'text-cyan-300' : 'text-slate-700'
                  }`}>
                    Drag & drop an underwater image, video, or sonar file here
                  </p>
                  <p className={`text-xs mb-3 ${
                    theme === 'dark' ? 'text-cyan-400/60' : 'text-slate-500'
                  }`}>
                    or
                  </p>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      document.querySelector('input[type="file"]').click();
                    }}
                    className="btn-primary mb-2 text-sm py-2 px-4"
                  >
                    Choose File
                  </button>
                  {selectedImage && (
                    <p className={`text-xs ${
                      theme === 'dark' ? 'text-green-400' : 'text-green-600'
                    }`}>
                      ✓ File uploaded successfully
                    </p>
                  )}
                  <input
                    type="file"
                    accept="image/*,video/*,.xtf,.sdf,.s7k,.raw,.kcd"
                    onChange={handleImageUpload}
                    className="hidden"
                  />
                </div>
                
                {selectedImage && (
                  <div className="mt-4">
                    <button
                      onClick={handleEnhancement}
                      disabled={isProcessing}
                      className="btn-primary w-full text-sm py-2"
                    >
                      Enhance Media
                    </button>
                  </div>
                )}
              </div>
            </div>
          </motion.div>

          {/* Processing Pipeline */}
          <motion.div
            className="underwater-card p-6 opacity-90"
            initial={{ opacity: 0, x: 20 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.4, duration: 0.6 }}
          >
            <h2 className={`text-xl font-semibold mb-6 ${
              theme === 'dark' ? 'text-cyan-100' : 'text-slate-800'
            }`}>Processing Pipeline</h2>

            <div className="space-y-4">
              {processingSteps.map((step, index) => (
                <motion.div
                  key={step.id}
                  className={`flex items-center space-x-4 p-3 rounded-lg border ${getStepStatus(step.status)}`}
                  initial={{ opacity: 0, x: -10 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: index * 0.08, duration: 0.3 }}
                >
                  <div className={`w-8 h-8 rounded-full border-2 flex items-center justify-center ${
                    step.status === 'completed'
                      ? 'border-green-400 bg-green-400'
                      : step.status === 'active'
                        ? 'border-cyan-400 bg-cyan-400'
                        : theme === 'dark'
                          ? 'border-slate-600'
                          : 'border-slate-300'
                  }`}>
                    {step.status === 'completed' ? (
                      <CheckCircle size={16} className="text-white" />
                    ) : step.status === 'active' ? (
                      <motion.div
                        className="w-3 h-3 bg-white rounded-full"
                        animate={{ scale: [0.8, 1.2, 0.8] }}
                        transition={{ duration: 1.2, repeat: Infinity }}
                      />
                    ) : (
                      <div className={`w-3 h-3 rounded-full ${
                        theme === 'dark' ? 'bg-slate-600' : 'bg-slate-300'
                      }`} />
                    )}
                  </div>
                  <span className={`font-medium ${
                    step.status === 'active'
                      ? (theme === 'dark' ? 'text-cyan-200' : 'text-cyan-700')
                      : step.status === 'completed'
                        ? (theme === 'dark' ? 'text-green-300' : 'text-green-800')
                        : (theme === 'dark' ? 'text-slate-400' : 'text-slate-600')
                  }`}>
                    {step.name}
                  </span>
                </motion.div>
              ))}
            </div>
          </motion.div>

          {/* Results Section */}
          {result && (
            <motion.div
              id="enhancement-results"
              className="underwater-card p-8 lg:col-span-2 opacity-90"
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.4 }}
            >
              <div className="flex justify-between items-center mb-8">
                <h2 className={`text-xl font-semibold ${theme === 'dark' ? 'text-cyan-100' : 'text-slate-800'}`}>Analysis Results</h2>
                <div className="flex items-center gap-3">
                  {!result.isVideo && (
                    <button
                      onClick={async () => {
                        try {
                          const response = await fetch('http://127.0.0.1:5000/generate_report', {
                            method: 'POST',
                            headers: {
                              'Content-Type': 'application/json',
                            },
                            body: JSON.stringify({
                              originalImage: result.originalImage,
                              enhancedImage: result.enhancedImage,
                              metrics: result.metrics
                            })
                          });
                          
                          if (!response.ok) {
                            throw new Error('Failed to generate report');
                          }
                          
                          const data = await response.json();
                          
                          // Create a download link for the PDF
                          const link = document.createElement('a');
                          link.href = data.report;
                          link.download = data.filename;
                          document.body.appendChild(link);
                          link.click();
                          document.body.removeChild(link);
                        } catch (error) {
                          console.error('Error generating report:', error);
                          alert('Failed to generate report. Please try again.');
                        }
                      }}
                      className="flex items-center space-x-2 btn-primary text-sm py-2 px-4"
                    >
                      <span>Generate Report</span>
                      <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth="2">
                        <path strokeLinecap="round" strokeLinejoin="round" d="M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                      </svg>
                    </button>
                  )}
                  {result.isVideo && (
                    <a
                      href={result.enhancedVideo}
                      download="enhanced-video.mp4"
                      className="flex items-center space-x-2 text-sm text-gray-600 hover:text-gray-800"
                    >
                      <span>Download Enhanced Video</span>
                      <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth="2">
                        <path strokeLinecap="round" strokeLinejoin="round" d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                        <polyline strokeLinecap="round" strokeLinejoin="round" points="7,10 12,15 17,10" />
                        <line strokeLinecap="round" x1="12" y1="15" x2="12" y2="3" />
                      </svg>
                    </a>
                  )}
                </div>
              </div>

              <div className="max-w-screen-xl mx-auto">
                {/* Media comparison - draggable overlay */}
                {/* New: Before/After slider */}
                <BeforeAfterSlider
                  isVideo={result.isVideo}
                  originalSrc={result.isVideo ? result.originalVideo : result.originalImage}
                  enhancedSrc={result.isVideo ? result.enhancedVideo : result.enhancedImage}
                  theme={theme}
                />

                {/* Keep annotated image (if any, and if not video) below the slider */}
                {!result.isVideo && result.annotatedImage && (
                  <div className="mt-8">
                    <p className={`text-sm mb-3 text-center ${theme === 'dark' ? 'text-cyan-300/70' : 'text-slate-600'}`}>Threat Detection</p>
                    <div className="w-full rounded-lg overflow-hidden border border-cyan-500/20 h-80 flex items-center justify-center">
                      <img src={result.annotatedImage} alt="Detection" className="w-full h-full object-contain bg-black" />
                    </div>
                  </div>
                )}

                {/* Metrics row - single line, scroll if overflow */}
                <div className="flex flex-nowrap justify-center gap-6 text-center mt-8 overflow-x-auto px-2">
                  <div className={`${theme === 'dark' ? 'border-slate-700 bg-slate-800/40' : 'border-slate-200 bg-white/60'} p-6 rounded-lg border flex flex-col items-center justify-center w-56`}>
                    <span className={`text-sm mb-3 ${theme === 'dark' ? 'text-cyan-300/70' : 'text-slate-600'}`}>SSIM</span>
                    <span className="font-mono text-3xl font-bold text-green-400">{result.metrics.ssim.toFixed(2)}</span>
                  </div>
                  <div className={`${theme === 'dark' ? 'border-slate-700 bg-slate-800/40' : 'border-slate-200 bg-white/60'} p-6 rounded-lg border flex flex-col items-center justify-center w-56 flex-none`}>
                    <span className={`text-sm mb-3 ${theme === 'dark' ? 'text-cyan-300/70' : 'text-slate-600'}`}>UQIM</span>
                    <span className="font-mono text-3xl font-bold text-blue-400">{result.metrics.uqim.toFixed(2)}</span>
                  </div>
                  <div className={`${theme === 'dark' ? 'border-slate-700 bg-slate-800/40' : 'border-slate-200 bg-white/60'} p-6 rounded-lg border flex flex-col items-center justify-center w-56 flex-none`}>
                    <span className={`text-sm mb-3 ${theme === 'dark' ? 'text-cyan-300/70' : 'text-slate-600'}`}>PSNR</span>
                    <span className="font-mono text-3xl font-bold text-yellow-400">{result.metrics.psnr.toFixed(2)} dB</span>
                  </div>
                  {typeof result.metrics.uciqe !== 'undefined' && result.metrics.uciqe !== null && (
                    <div className={`${theme === 'dark' ? 'border-slate-700 bg-slate-800/40' : 'border-slate-200 bg-white/60'} p-6 rounded-lg border flex flex-col items-center justify-center w-56 flex-none`}>
                      <span className={`text-sm mb-3 ${theme === 'dark' ? 'text-cyan-300/70' : 'text-slate-600'}`}>UCIQE</span>
                      <span className="font-mono text-3xl font-bold text-purple-400">{Number(result.metrics.uciqe).toFixed(2)}</span>
                    </div>
                  )}
                  {typeof result.metrics.niqe !== 'undefined' && result.metrics.niqe !== null && (
                    <div className={`${theme === 'dark' ? 'border-slate-700 bg-slate-800/40' : 'border-slate-200 bg-white/60'} p-6 rounded-lg border flex flex-col items-center justify-center w-56 flex-none`}>
                      <span className={`text-sm mb-3 ${theme === 'dark' ? 'text-cyan-300/70' : 'text-slate-600'}`}>NIQE</span>
                      <span className="font-mono text-3xl font-bold text-rose-400">{Number(result.metrics.niqe).toFixed(2)}</span>
                    </div>
                  )}
                </div>
              </div>
            </motion.div>
          )}
        </div>
      </div>
    </div>
  );
};

// New: Simple before-after slider component
function BeforeAfterSlider({ isVideo, originalSrc, enhancedSrc, theme }) {
  const [pos, setPos] = useState(50);
  const [isDragging, setIsDragging] = useState(false);
  const containerRef = React.useRef(null);
  const [baseSize, setBaseSize] = useState({ width: null, height: null });

  const onDrag = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX ?? (e.touches?.[0]?.clientX || 0);
    const pct = Math.min(100, Math.max(0, ((x - rect.left) / rect.width) * 100));
    setPos(pct);
  };

  // Compute fitted size of original media within the container (preserve aspect ratio).
  const computeBaseSize = (naturalW, naturalH) => {
    if (!containerRef.current || !naturalW || !naturalH) return;
    const { width: cw, height: ch } = containerRef.current.getBoundingClientRect();
    const scale = Math.min(cw / naturalW, ch / naturalH);
    setBaseSize({
      width: Math.round(naturalW * scale),
      height: Math.round(naturalH * scale),
    });
  };

  const onImageLoad = (e) => {
    const w = e.target.naturalWidth;
    const h = e.target.naturalHeight;
    computeBaseSize(w, h);
  };

  const onVideoMeta = (e) => {
    const w = e.target.videoWidth;
    const h = e.target.videoHeight;
    computeBaseSize(w, h);
  };

  const mediaStyle = baseSize.width && baseSize.height
    ? {
        width: `${baseSize.width}px`,
        height: `${baseSize.height}px`,
      }
    : { width: '100%', height: '100%' }; // fallback before load

  return (
    <div className="mb-8">
      <p className={`text-sm mb-3 text-center ${theme === 'dark' ? 'text-cyan-300/70' : 'text-slate-600'}`}>Drag to compare</p>
      <div
        ref={containerRef}
        className="relative w-full max-w-4xl mx-auto rounded-lg overflow-hidden border border-cyan-500/20 bg-black select-none h-80"
        onMouseMove={(e) => isDragging && onDrag(e)}
        onMouseDown={(e) => { setIsDragging(true); onDrag(e); }}
        onMouseUp={() => setIsDragging(false)}
        onMouseLeave={() => setIsDragging(false)}
        onTouchStart={(e) => { setIsDragging(true); onDrag(e); }}
        onTouchMove={(e) => isDragging && onDrag(e)}
        onTouchEnd={() => setIsDragging(false)}
      >
        {/* Base layer: Original */}
        <div className="absolute inset-0">
          {isVideo ? (
            <video
              src={originalSrc}
              autoPlay
              muted
              loop
              playsInline
              onLoadedMetadata={onVideoMeta}
              className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2"
              style={mediaStyle}
            />
          ) : (
            <img
              src={originalSrc}
              alt="Original"
              onLoad={onImageLoad}
              className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2"
              style={mediaStyle}
            />
          )}
        </div>

        {/* Top layer: Enhanced, clipped by pos; uses the same computed size as original */}
        <div
          className="absolute inset-0 pointer-events-none"
          style={{ clipPath: `inset(0 ${100 - pos}% 0 0)` }}
        >
          {isVideo ? (
            <video
              src={enhancedSrc}
              autoPlay
              muted
              loop
              playsInline
              className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2"
              style={mediaStyle}
            />
          ) : (
            <img
              src={enhancedSrc}
              alt="Enhanced"
              className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2"
              style={mediaStyle}
            />
          )}
        </div>

        {/* Divider handle */}
        <div
          className="absolute top-0 bottom-0"
          style={{ left: `${pos}%`, transform: 'translateX(-50%)' }}
        >
          <div className={`h-full w-0.5 ${theme === 'dark' ? 'bg-cyan-400' : 'bg-blue-500'}`}></div>
          <div
            className={`absolute top-1/2 -mt-4 -ml-3 w-6 h-6 rounded-full flex items-center justify-center cursor-ew-resize ${
              theme === 'dark' ? 'bg-cyan-500 text-white' : 'bg-blue-500 text-white'
            }`}
            style={{ left: '50%' }}
            onMouseDown={() => setIsDragging(true)}
            onTouchStart={() => setIsDragging(true)}
          >
            ||
          </div>
        </div>

        {/* Accessible input control */}
        <input
          type="range"
          min="0"
          max="100"
          value={pos}
          onChange={(e) => setPos(Number(e.target.value))}
          className="absolute left-4 right-4 bottom-4"
        />
      </div>
    </div>
  );
}

export default ImageEnhancementPage;