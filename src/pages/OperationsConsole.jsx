import React, { useState, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { useDropzone } from 'react-dropzone';
import { Upload, CheckCircle, Activity } from 'lucide-react';
import Navigation from '../components/Navigation';
import { useTheme } from '../contexts/ThemeContext';
import { useNavigate } from 'react-router-dom';

const OperationsConsole = () => {
  const { theme } = useTheme();
  const navigate = useNavigate();
  const [uploadedImage, setUploadedImage] = useState(null);
  const [selectedFile, setSelectedFile] = useState(null);
  const [isVideo, setIsVideo] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [processingSteps, setProcessingSteps] = useState([
    { id: '1', name: 'Uploaded File', status: 'pending' },
    { id: '2', name: 'Processing', status: 'pending' },
    { id: '3', name: 'Enhancement', status: 'pending' },
    { id: '4', name: 'Threat Detection', status: 'pending' },
    { id: '5', name: 'Completed', status: 'pending' },
  ]);
  const [result, setResult] = useState(null);
  const [explainability, setExplainability] = useState(null);
  const [isExplaining, setIsExplaining] = useState(false);
  const [isGeneratingReport, setIsGeneratingReport] = useState(false);

  const handleGenerateReport = async () => {
    if (!result || !result.annotatedImage) return;
    
    setIsGeneratingReport(true);
    try {
      // Prepare detections data from explainability if available
      let detections = [];
      if (explainability && explainability.explanations) {
        detections = explainability.explanations.map(exp => ({
          class: exp.class,
          confidence: exp.confidence,
          risk_level: exp.threat_info.risk_level,
          explanation: exp.explanation
        }));
      }
      
      const response = await fetch('http://127.0.0.1:5000/generate_detection_report', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          originalImage: result.originalImage,
          detectedImage: result.annotatedImage,
          detections: detections,
          metrics: result.metrics
        })
      });
      
      if (!response.ok) {
        throw new Error('Failed to generate report');
      }
      
      const data = await response.json();
      
      // Download the PDF
      const link = document.createElement('a');
      link.href = data.report;
      link.download = data.filename;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      
    } catch (error) {
      console.error('Error generating report:', error);
      alert('Failed to generate report. Please try again.');
    } finally {
      setIsGeneratingReport(false);
    }
  };

  const handleExplainDetection = async () => {
    if (!result || !result.annotatedImage) return;
    
    setIsExplaining(true);
    try {
      const response = await fetch('http://127.0.0.1:5000/explain_detection', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          image: result.enhancedImage,
          detections: []
        })
      });
      
      if (!response.ok) {
        throw new Error('Failed to generate explanation');
      }
      
      const data = await response.json();
      setExplainability(data);
    } catch (error) {
      console.error('Error generating explanation:', error);
      alert('Failed to generate explanation. Please try again.');
    } finally {
      setIsExplaining(false);
    }
  };

  const processImage = async () => {
    setIsProcessing(true);
    setResult(null);

    // Reset all steps to pending
    setProcessingSteps(steps => 
      steps.map(step => ({ ...step, status: 'pending' }))
    );

    // Step 1: Uploaded File
    setProcessingSteps(prevSteps =>
      prevSteps.map(step =>
        step.id === '1' ? { ...step, status: 'completed' } : step
      )
    );
    await new Promise(resolve => setTimeout(resolve, 600));

    // Step 2: Processing (active)
    setProcessingSteps(prevSteps =>
      prevSteps.map(step =>
        step.id === '2' ? { ...step, status: 'active' } : step
      )
    );
    await new Promise(resolve => setTimeout(resolve, 600));

    // Step 2: Processing (completed)
    setProcessingSteps(prevSteps =>
      prevSteps.map(step =>
        step.id === '2' ? { ...step, status: 'completed' } : step
      )
    );

    // Step 3: Enhancement (active)
    setProcessingSteps(prevSteps =>
      prevSteps.map(step =>
        step.id === '3' ? { ...step, status: 'active' } : step
      )
    );
    await new Promise(resolve => setTimeout(resolve, 600));

    // Step 3: Enhancement (completed)
    setProcessingSteps(prevSteps =>
      prevSteps.map(step =>
        step.id === '3' ? { ...step, status: 'completed' } : step
      )
    );

    // Step 4: Threat Detection (active)
    setProcessingSteps(prevSteps =>
      prevSteps.map(step =>
        step.id === '4' ? { ...step, status: 'active' } : step
      )
    );

    try {
      if (!selectedFile) throw new Error('No file selected');
      const base = process.env.REACT_APP_API_URL || 'http://127.0.0.1:5000';

      let resultData = null;

      if (isVideo) {
        const { enhanceDetectVideo } = await import('../services/enhancementApi');
        const fd = new FormData();
        fd.append('video', selectedFile);
        const json = await enhanceDetectVideo(fd);

        const preview = json.annotated_preview || json.preview || json.annotated_image;
        const videoOut = json.video_out || json.video_url || json.output;

        const rawMetrics = json.metrics || json.metric || json.scores || {};
        const m = {
          psnr: Number(rawMetrics.psnr ?? 0),
          ssim: Number(rawMetrics.ssim ?? 0),
          uqim: Number((rawMetrics.uqim ?? rawMetrics.uqi ?? 0)),
          uciqe: (rawMetrics.uciqe !== undefined && rawMetrics.uciqe !== null) ? Number(rawMetrics.uciqe) : undefined,
          niqe: (rawMetrics.niqe !== undefined && rawMetrics.niqe !== null) ? Number(rawMetrics.niqe) : undefined,
        };

        resultData = {
          isVideo: true,
          originalImage: uploadedImage,
          enhancedImage: videoOut ? (String(videoOut).startsWith('http') ? videoOut : `${base}${videoOut}`) : uploadedImage,
          annotatedPreview: preview ? (String(preview).startsWith('data:') || String(preview).startsWith('http') ? preview : `${base}${preview}`) : null,
          metrics: m,
        };
      } else {
        const { enhanceDetectImage } = await import('../services/enhancementApi');
        const fd = new FormData();
        fd.append('image', selectedFile);
        const json = await enhanceDetectImage(fd);

        const enhanced = json.enhanced_image || json.image || json.enhanced_path || json.enhanced;
        let annotated = json.annotated_image || json.detection || json.annotated_path || json.annotated || json.annotated_url;

        const rawMetrics = json.metrics || json.metric || json.scores || {};
        const m = {
          psnr: Number(rawMetrics.psnr ?? 0),
          ssim: Number(rawMetrics.ssim ?? 0),
          uqim: Number((rawMetrics.uqim ?? rawMetrics.uqi ?? 0)),
          uciqe: (rawMetrics.uciqe !== undefined && rawMetrics.uciqe !== null) ? Number(rawMetrics.uciqe) : undefined,
          niqe: (rawMetrics.niqe !== undefined && rawMetrics.niqe !== null) ? Number(rawMetrics.niqe) : undefined,
        };

        resultData = {
          isVideo: false,
          originalImage: uploadedImage,
          enhancedImage: enhanced ? (String(enhanced).startsWith('data:') || String(enhanced).startsWith('http') ? enhanced : `${base}${enhanced}`) : uploadedImage,
          annotatedImage: annotated ? (String(annotated).startsWith('data:') || String(annotated).startsWith('http') ? annotated : `${base}${annotated}`) : null,
          metrics: m,
        };
      }

      // Step 4: Threat Detection (completed)
      setProcessingSteps(prevSteps =>
        prevSteps.map(step =>
          step.id === '4' ? { ...step, status: 'completed' } : step
        )
      );
      await new Promise(resolve => setTimeout(resolve, 600));

      // Step 5: Completed
      setProcessingSteps(prevSteps =>
        prevSteps.map(step =>
          step.id === '5' ? { ...step, status: 'completed' } : step
        )
      );
      await new Promise(resolve => setTimeout(resolve, 400));

      // Only NOW display the result
      setResult(resultData);

    } catch (e) {
      console.error('Pipeline failed', e);
      // Mark pipeline as failed
      setProcessingSteps(prevSteps =>
        prevSteps.map(step =>
          step.status === 'active' ? { ...step, status: 'pending' } : step
        )
      );
    }

    setIsProcessing(false);
  };

  const onDrop = useCallback((acceptedFiles) => {
    const file = acceptedFiles[0];
    if (file) {
      if (file.type && file.type.startsWith('video')) {
        const url = URL.createObjectURL(file);
        setUploadedImage(url);
        setIsVideo(true);
        setSelectedFile(file);
        setResult(null);
      } else {
        const reader = new FileReader();
        reader.onload = (event) => {
          setUploadedImage(event.target.result);
          setResult(null);
        };
        reader.readAsDataURL(file);
        setIsVideo(false);
        setSelectedFile(file);
      }
    }
  }, []);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: { 'image/*': [], 'video/*': [] },
    multiple: false
  });

  const getStepStatus = (status) => {
    const completed = theme === 'dark'
      ? 'text-green-200 border-green-400 bg-green-700/20'
      : 'text-green-700 border-green-400 bg-green-50';
    const active = theme === 'dark'
      ? 'text-cyan-200 border-cyan-400 bg-cyan-700/20'
      : 'text-cyan-700 border-cyan-400 bg-cyan-50';
    const idle = theme === 'dark'
      ? 'text-slate-400 border-slate-600 bg-slate-800/50'
      : 'text-slate-600 border-slate-300 bg-slate-50';
    switch (status) {
      case 'completed': return completed;
      case 'active': return active;
      default: return idle;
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
            Operations Console
          </h1>
          <p className={`${
            theme === 'dark' ? 'text-cyan-200/70' : 'text-slate-600'
          }`}>
            Complete underwater media analysis workflow
          </p>
        </motion.div>

        <div className="grid lg:grid-cols-2 gap-8 mt-16">
          {/* Upload Section */}
          <motion.div
            className="underwater-card p-6 opacity-90"
            initial={{ opacity: 0, x: -20 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.2, duration: 0.6 }}
          >
            <h2 className={`text-xl font-semibold mb-4 ${
              theme === 'dark' ? 'text-cyan-100' : 'text-slate-800'
            }`}>File Upload</h2>

            <div className="flex-1 flex flex-col justify-center">
              <div {...getRootProps()} className={`border-2 border-dashed rounded-lg p-6 text-center transition-colors cursor-pointer flex flex-col items-center justify-center ${
                isDragActive
                  ? theme === 'dark'
                    ? 'border-cyan-400 bg-cyan-400/10'
                    : 'border-blue-400 bg-blue-50'
                  : theme === 'dark'
                    ? 'border-cyan-500/30 hover:border-cyan-400/50'
                    : 'border-slate-300 hover:border-blue-400'
              }`}>
                <input {...getInputProps()} />
                <Upload className={`mx-auto mb-3 ${
                  theme === 'dark' ? 'text-cyan-400' : 'text-slate-500'
                }`} size={32} />
                <p className={`mb-2 text-sm ${
                  theme === 'dark' ? 'text-cyan-300' : 'text-slate-700'
                }`}>
                  {isDragActive ? 'Drop the file here' : 'Drag & drop an underwater image, video, or sonar file here'}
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
                {uploadedImage && (
                  <p className={`text-xs ${
                    theme === 'dark' ? 'text-green-400' : 'text-green-600'
                  }`}>
                    ✓ File uploaded successfully
                  </p>
                )
                }
              </div>
              
              {uploadedImage && (
                <div className="mt-4">
                  <button
                    onClick={processImage}
                    disabled={isProcessing}
                    className="btn-primary w-full text-sm py-2"
                  >
                    Start Analysis
                  </button>
                </div>
              )}
            </div>
          </motion.div>

          {/* Processing Steps */}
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
                  transition={{ delay: index * 0.1, duration: 0.4 }}
                >
                  <div className={`w-6 h-6 rounded-full border-2 flex items-center justify-center ${
                    step.status === 'completed'
                      ? 'border-green-400 bg-green-400'
                      : step.status === 'active'
                        ? 'border-cyan-400 bg-cyan-400'
                        : theme === 'dark'
                          ? 'border-slate-600'
                          : 'border-slate-300'
                  }`}>
                    {step.status === 'completed' ? (
                      <CheckCircle size={12} className="text-white" />
                    ) : step.status === 'active' ? (
                      <motion.div
                        className="w-2 h-2 bg-white rounded-full"
                        animate={{ scale: [0.8, 1.2, 0.8] }}
                        transition={{ duration: 1.5, repeat: Infinity }}
                      />
                    ) : (
                      <div className={`w-2 h-2 rounded-full ${
                        theme === 'dark' ? 'bg-slate-600' : 'bg-slate-300'
                      }`} />
                    )}
                  </div>
                  <span className={`font-medium text-sm ${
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
        </div>

        {/* Results Section */}
        <AnimatePresence>
          {result && (
            <motion.div
              id="results-section"
              className="underwater-card p-6 mt-8"
              initial={{ opacity: 0, y: 20, scale: 0.95 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 20, scale: 0.95 }}
              transition={{ duration: 0.6 }}
            >
              <div className="flex justify-between items-center mb-6">
                <h2 className={`text-xl font-semibold ${theme === 'dark' ? 'text-cyan-100' : 'text-slate-800'}`}>Analysis Results</h2>
                <div className="flex items-center gap-3">
                  {!result.isVideo && result.annotatedImage && (
                    <button
                      onClick={handleExplainDetection}
                      disabled={isExplaining}
                      className="btn-primary text-sm py-2 px-4"
                    >
                      {isExplaining ? 'Generating...' : '🔍 Explain Why Threat'}
                    </button>
                  )}
                  {!result.isVideo && result.annotatedImage && (
                    <button
                      onClick={handleGenerateReport}
                      disabled={isGeneratingReport}
                      className="btn-secondary text-sm py-2 px-4"
                    >
                      {isGeneratingReport ? 'Generating...' : '📄 Generate Report'}
                    </button>
                  )}
                </div>
              </div>

              {/* Media Comparison - conditional columns to avoid empty space */}
              <div className="mb-8">
                {/* Show only two panels: Original and Enhanced+Detected. Use detection when available. */}
                <div className={`grid grid-cols-2 gap-6`}>
                  <div className="text-center">
                    <p className={`text-sm mb-2 ${
                      theme === 'dark' ? 'text-cyan-300/70' : 'text-slate-600'
                    }`}>Original</p>
                    <div className="w-full h-64 rounded-lg overflow-hidden border border-cyan-500/20">
                      {result.isVideo ? (
                        <video src={result.originalImage} autoPlay muted loop playsInline className="w-full h-full object-contain bg-black" />
                      ) : (
                        <img
                          src={result.originalImage}
                          alt="Original"
                          className="w-full h-full object-contain bg-black"
                        />
                      )}
                    </div>
                  </div>
                  <div className="text-center">
                    <p className={`text-sm mb-2 ${
                      theme === 'dark' ? 'text-cyan-300/70' : 'text-slate-600'
                    }`}>Enhanced + Detected Output</p>
                    <div className="w-full h-64 rounded-lg overflow-hidden border border-cyan-500/20 flex items-center justify-center">
                      {result.isVideo ? (
                        // For video, show enhanced video; if a preview exists, show that instead
                        result.annotatedPreview ? (
                          <img src={result.annotatedPreview} alt="Detection Preview" className="w-full h-full object-contain bg-black" />
                        ) : (
                          <video src={result.enhancedImage} autoPlay muted loop playsInline className="w-full h-full object-contain bg-black" />
                        )
                      ) : (
                        result.annotatedImage ? (
                          <img
                            src={result.annotatedImage}
                            alt="Detected"
                            className="w-full h-full object-contain bg-black"
                          />
                        ) : (
                          <div className={`text-xs ${theme === 'dark' ? 'text-cyan-300/70' : 'text-slate-500'}`}>
                            No detections; showing enhanced output.
                            <img src={result.enhancedImage} alt="Enhanced" className="w-full h-full object-contain bg-black" />
                          </div>
                        )
                      )}
                    </div>
                  </div>
                </div>
              </div>

              {/* Metrics Cards - single line, scroll if overflow */}
              <div className="flex flex-nowrap justify-center gap-4 overflow-x-auto px-2">
                {(() => {
                  const cards = [
                    { label: 'SSIM', value: result.metrics.ssim, unit: '', color: 'text-green-400' },
                    { label: 'UQIM', value: result.metrics.uqim, unit: '', color: 'text-blue-400' },
                    { label: 'PSNR', value: result.metrics.psnr, unit: 'dB', color: 'text-yellow-400' }
                  ];
                  if (typeof result.metrics.uciqe !== 'undefined' && result.metrics.uciqe !== null) {
                    cards.push({ label: 'UCIQE', value: Number(result.metrics.uciqe), unit: '', color: 'text-purple-400' });
                  }
                  if (typeof result.metrics.niqe !== 'undefined' && result.metrics.niqe !== null) {
                    cards.push({ label: 'NIQE', value: Number(result.metrics.niqe), unit: '', color: 'text-rose-400' });
                  }
                  return cards;
                })().map((metric) => (
                  <div
                    key={metric.label}
                    className={`p-6 rounded-lg border text-center w-56 flex-none ${
                      theme === 'dark'
                        ? 'border-slate-700 bg-slate-800/40'
                        : 'border-slate-200 bg-white/60'
                    }`}
                  >
                    <p className={`text-sm mb-2 ${
                      theme === 'dark' ? 'text-cyan-300/70' : 'text-slate-600'
                    }`}>{metric.label}</p>
                    <p className={`text-2xl font-mono font-bold ${metric.color}`}>
                      {metric.value.toFixed(2)}{metric.unit}
                    </p>
                  </div>
                ))}
              </div>

              {/* Video Player for Annotated Video - only if result is video and enhancedImage is available */}
              {result.isVideo && result.enhancedImage && (
                <video
                  controls
                  className="w-full h-auto rounded-lg border border-slate-200 shadow-md"
                  src={result.enhancedImage}
                />
              )}

              {/* Explainability Section */}
              {explainability && explainability.explanations && explainability.explanations.length > 0 && (
                <div className="mt-8">
                  <h3 className={`text-xl font-semibold mb-6 text-center ${theme === 'dark' ? 'text-cyan-100' : 'text-slate-800'}`}>
                    🧠 Threat Detection Explainability
                  </h3>
                  <div className="max-w-4xl mx-auto space-y-6">
                    {explainability.explanations.map((exp, idx) => (
                      <div key={idx} className={`p-6 rounded-lg border ${
                        theme === 'dark' 
                          ? 'border-slate-700 bg-slate-800/40' 
                          : 'border-slate-200 bg-white'
                      }`}>
                        {/* Detection Info */}
                        <div className="mb-4 text-center">
                          <span className={`inline-block px-4 py-2 rounded-full text-sm font-semibold ${
                            exp.threat_info.risk_level === 'CRITICAL' 
                              ? 'bg-red-500 text-white'
                              : exp.threat_info.risk_level === 'HIGH'
                                ? 'bg-orange-500 text-white'
                                : 'bg-yellow-500 text-black'
                          }`}>
                            {exp.threat_info.risk_level} RISK
                          </span>
                          <h4 className={`text-2xl font-bold mt-3 ${
                            theme === 'dark' ? 'text-cyan-100' : 'text-slate-800'
                          }`}>
                            {exp.class.toUpperCase()} DETECTED ({exp.confidence}% Confidence)
                          </h4>
                        </div>

                        {/* Explanation */}
                        <div className="mb-4">
                          <h5 className={`text-base font-semibold mb-2 ${
                            theme === 'dark' ? 'text-cyan-300' : 'text-slate-700'
                          }`}>Why This is a Threat:</h5>
                          <p className={`text-sm leading-relaxed ${
                            theme === 'dark' ? 'text-slate-300' : 'text-slate-600'
                          }`}>
                            {exp.explanation}
                          </p>
                        </div>

                        <div className="grid md:grid-cols-2 gap-4">
                          {/* Characteristics */}
                          <div className="mb-4">
                            <h5 className={`text-sm font-semibold mb-2 ${
                              theme === 'dark' ? 'text-cyan-300' : 'text-slate-700'
                            }`}>Detected Characteristics:</h5>
                            <ul className={`text-xs space-y-1 ${
                              theme === 'dark' ? 'text-slate-400' : 'text-slate-600'
                            }`}>
                              {exp.threat_info.characteristics.map((char, i) => (
                                <li key={i}>• {char}</li>
                              ))}
                            </ul>
                          </div>

                          {/* Why Threat */}
                          <div className="mb-4">
                            <h5 className={`text-sm font-semibold mb-2 ${
                              theme === 'dark' ? 'text-cyan-300' : 'text-slate-700'
                            }`}>Threat Assessment:</h5>
                            <p className={`text-xs ${
                              theme === 'dark' ? 'text-slate-400' : 'text-slate-600'
                            }`}>
                              {exp.threat_info.why_threat}
                            </p>
                          </div>
                        </div>

                        {/* Recommended Action */}
                        <div className={`p-4 rounded-lg mt-4 ${
                          theme === 'dark' ? 'bg-cyan-900/20' : 'bg-cyan-50'
                        }`}>
                          <h5 className={`text-sm font-semibold mb-2 ${
                            theme === 'dark' ? 'text-cyan-300' : 'text-cyan-700'
                          }`}>⚠️ Recommended Action:</h5>
                          <p className={`text-sm ${
                            theme === 'dark' ? 'text-cyan-200' : 'text-cyan-800'
                          }`}>
                            {exp.threat_info.recommended_action}
                          </p>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
};

export default OperationsConsole;