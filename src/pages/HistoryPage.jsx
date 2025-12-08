import React, { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { useTheme } from '../contexts/ThemeContext';
import { useNavigate } from 'react-router-dom';
import { Search, Filter, Calendar, Image as ImageIcon, AlertCircle, TrendingUp, Clock, ChevronDown, ChevronUp } from 'lucide-react';

const HistoryPage = () => {
  const { theme } = useTheme();
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState('enhancement');
  const [enhancementLogs, setEnhancementLogs] = useState([]);
  const [detectionLogs, setDetectionLogs] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [searchTerm, setSearchTerm] = useState('');
  const [expandedItems, setExpandedItems] = useState({});

  useEffect(() => {
    fetchHistory();
  }, [activeTab]);

  const fetchHistory = async () => {
    setLoading(true);
    setError('');
    
    try {
      const user = JSON.parse(localStorage.getItem('user'));
      if (!user || !user.username) {
        setError('User not logged in');
        return;
      }

      const endpoint = activeTab === 'enhancement' 
        ? `http://localhost:5000/history/enhancement/${user.username}`
        : `http://localhost:5000/history/detection/${user.username}`;
      
      const response = await fetch(endpoint);
      const data = await response.json();

      if (response.ok) {
        if (activeTab === 'enhancement') {
          setEnhancementLogs(data.logs || []);
        } else {
          setDetectionLogs(data.logs || []);
        }
      } else {
        setError(data.message || 'Failed to fetch history');
      }
    } catch (err) {
      setError('Unable to connect to server');
      console.error('Error fetching history:', err);
    } finally {
      setLoading(false);
    }
  };

  const toggleExpand = (index) => {
    setExpandedItems(prev => ({
      ...prev,
      [index]: !prev[index]
    }));
  };

  const filteredLogs = (logs) => {
    if (!searchTerm) return logs;
    return logs.filter(log => 
      log.image_name.toLowerCase().includes(searchTerm.toLowerCase())
    );
  };

  const formatDate = (timestamp) => {
    const date = new Date(timestamp);
    return date.toLocaleString('en-US', {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit'
    });
  };

  const getOperationBadgeColor = (operationType) => {
    // Higher-contrast badges for visibility in both themes
    const green = theme === 'dark'
      ? 'bg-green-600/30 text-green-200 border border-green-500/40'
      : 'bg-green-100 text-green-800 border border-green-200';
    const purple = theme === 'dark'
      ? 'bg-purple-600/30 text-purple-200 border border-purple-500/40'
      : 'bg-purple-100 text-purple-800 border border-purple-200';
    const orange = theme === 'dark'
      ? 'bg-orange-600/30 text-orange-200 border border-orange-500/40'
      : 'bg-orange-100 text-orange-800 border border-orange-200';
    const gray = theme === 'dark'
      ? 'bg-slate-600/30 text-slate-200 border border-slate-500/40'
      : 'bg-slate-100 text-slate-800 border border-slate-200';

    const colors = {
      'image_enhancement': green,
      'video_enhancement': green,
      'enhance': green,
      'enhance_then_detect': purple,
      'enhance_video': green,
      'enhance_detect_video': orange,
    };
    return colors[operationType] || gray;
  };

  const renderEnhancementCard = (log, index) => {
    const isExpanded = expandedItems[index];
    
    return (
      <motion.div
        key={index}
        className={`rounded-lg p-4 border ${
          theme === 'dark'
            ? 'bg-deepSea-800/50 border-cyan-500/20 hover:border-cyan-500/40'
            : 'bg-white border-slate-200 hover:border-blue-300'
        } transition-all duration-300`}
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: index * 0.05 }}
      >
        <div className="flex items-start justify-between">
          <div className="flex items-start space-x-3 flex-1">
            <div className={`p-2 rounded-lg ${
              theme === 'dark' ? 'bg-green-600/20' : 'bg-green-100'
            }`}>
              <ImageIcon size={20} className={theme === 'dark' ? 'text-green-300' : 'text-green-600'} />
            </div>
            
            <div className="flex-1">
              <h3 className={`font-semibold ${theme === 'dark' ? 'text-cyan-100' : 'text-slate-800'}`}>
                {log.image_name}
              </h3>
              <div className="flex items-center space-x-3 mt-2">
                <span className={`px-2 py-1 rounded text-xs border ${getOperationBadgeColor(log.operation_type)}`}>
                  {log.operation_type.replace(/_/g, ' ').toUpperCase()}
                </span>
                <span className={`flex items-center space-x-1 text-xs ${
                  theme === 'dark' ? 'text-slate-400' : 'text-slate-500'
                }`}>
                  <Clock size={12} />
                  <span>{formatDate(log.timestamp)}</span>
                </span>
              </div>
            </div>
          </div>

          <button
            onClick={() => toggleExpand(index)}
            className={`ml-4 p-2 rounded-lg ${
              theme === 'dark' ? 'hover:bg-cyan-600/20' : 'hover:bg-blue-100'
            }`}
          >
            {isExpanded ? (
              <ChevronUp size={18} className={theme === 'dark' ? 'text-cyan-300' : 'text-blue-600'} />
            ) : (
              <ChevronDown size={18} className={theme === 'dark' ? 'text-cyan-300' : 'text-blue-600'} />
            )}
          </button>
        </div>

        {/* Enhanced Image Preview */}
        {isExpanded && (log.enhanced_path || log.image_name) && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            className={`mt-4 pt-4 border-t ${
              theme === 'dark' ? 'border-cyan-500/20' : 'border-slate-200'
            }`}
          >
            <h4 className={`text-sm font-semibold mb-3 ${
              theme === 'dark' ? 'text-cyan-200' : 'text-slate-700'
            }`}>Enhanced Image</h4>
            <div className="w-full rounded-lg overflow-hidden border border-cyan-500/20 h-64 flex items-center justify-center bg-black/10">
              <img
                src={log.enhanced_path
                  ? `http://localhost:5000/${log.enhanced_path}`
                  : `http://localhost:5000/outputs/${log.image_name}`}
                alt={log.image_name || 'enhanced'}
                className="max-h-64 w-auto object-contain"
                onError={(e) => { e.currentTarget.style.display = 'none'; }}
              />
            </div>
          </motion.div>
        )}

        {/* Expanded Metrics */}
        {isExpanded && log.metrics && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            className={`mt-4 pt-4 border-t ${
              theme === 'dark' ? 'border-cyan-500/20' : 'border-slate-200'
            }`}
          >
            <h4 className={`text-sm font-semibold mb-3 ${
              theme === 'dark' ? 'text-cyan-200' : 'text-slate-700'
            }`}>
              Quality Metrics
            </h4>
            <div className="grid grid-cols-3 gap-4">
              <div className={`p-3 rounded-lg ${
                theme === 'dark' ? 'bg-deepSea-700/50' : 'bg-slate-50'
              }`}>
                <p className={`text-xs ${theme === 'dark' ? 'text-slate-400' : 'text-slate-500'}`}>
                  PSNR
                </p>
                <p className={`text-lg font-bold ${theme === 'dark' ? 'text-cyan-300' : 'text-blue-600'}`}>
                  {log.metrics.psnr?.toFixed(2) || 'N/A'}
                </p>
              </div>
              <div className={`p-3 rounded-lg ${
                theme === 'dark' ? 'bg-deepSea-700/50' : 'bg-slate-50'
              }`}>
                <p className={`text-xs ${theme === 'dark' ? 'text-slate-400' : 'text-slate-500'}`}>
                  SSIM
                </p>
                <p className={`text-lg font-bold ${theme === 'dark' ? 'text-cyan-300' : 'text-blue-600'}`}>
                  {log.metrics.ssim?.toFixed(3) || 'N/A'}
                </p>
              </div>
              <div className={`p-3 rounded-lg ${
                theme === 'dark' ? 'bg-deepSea-700/50' : 'bg-slate-50'
              }`}>
                <p className={`text-xs ${theme === 'dark' ? 'text-slate-400' : 'text-slate-500'}`}>
                  UQI
                </p>
                <p className={`text-lg font-bold ${theme === 'dark' ? 'text-cyan-300' : 'text-blue-600'}`}>
                  {log.metrics.uqi?.toFixed(3) || 'N/A'}
                </p>
              </div>
            </div>
          </motion.div>
        )}
      </motion.div>
    );
  };

  const renderDetectionCard = (log, index) => {
    const isExpanded = expandedItems[index];
    const normalizeLabel = (s) => {
      const x = String(s).toLowerCase().replace(/object_class_/g, '').replace(/_/g, ' ');
      if (x.trim() === 'rock') return 'mine';
      if (['submarine','diver','mine'].includes(x.trim())) return x.trim();
      return x.trim();
    };
    const displayNames = (log.labels && log.labels.length ? log.labels : log.detections || [])
      .filter(d => d && String(d).toLowerCase() !== 'no_threats')
      .map(normalizeLabel);
    
    return (
      <motion.div
        key={index}
        className={`rounded-lg p-4 border ${
          theme === 'dark'
            ? 'bg-deepSea-800/50 border-cyan-500/20 hover:border-cyan-500/40'
            : 'bg-white border-slate-200 hover:border-blue-300'
        } transition-all duration-300`}
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: index * 0.05 }}
      >
        <div className="flex items-start justify-between">
          <div className="flex items-start space-x-3 flex-1">
            <div className={`p-2 rounded-lg ${
              Array.isArray(log.detections) && log.detections.length > 0 && !log.detections.includes('no_threats')
                ? theme === 'dark' ? 'bg-red-600/20' : 'bg-red-100'
                : theme === 'dark' ? 'bg-green-600/20' : 'bg-green-100'
            }`}>
              <AlertCircle size={20} className={
                log.detections && log.detections.length > 0 && !log.detections.includes('no_threats')
                  ? theme === 'dark' ? 'text-red-300' : 'text-red-600'
                  : theme === 'dark' ? 'text-green-300' : 'text-green-600'
              } />
            </div>
            
            <div className="flex-1">
              <h3 className={`font-semibold ${theme === 'dark' ? 'text-cyan-100' : 'text-slate-800'}`}>
                {log.image_name}
              </h3>
              {/* Detected threat names preview on card */}
              {displayNames.length > 0 && (
                <p className={`mt-1 text-sm ${theme === 'dark' ? 'text-slate-300' : 'text-slate-600'}`}>
                  <span className="font-medium">Threats detected:</span>{' '}
                  {displayNames.join(', ')}
                </p>
              )}
              <div className="flex items-center space-x-3 mt-2">
                <span className={`px-3 py-1.5 rounded text-sm font-semibold ${
                  log.detections && log.detections.length > 0 && !log.detections.includes('no_threats')
                    ? (theme === 'dark' 
                        ? 'bg-red-600/30 text-red-200 border border-red-500/40'
                        : 'bg-red-100 text-red-800 border border-red-200')
                    : (theme === 'dark'
                        ? 'bg-green-600/30 text-green-200 border border-green-500/40'
                        : 'bg-green-100 text-green-800 border border-green-200')
                }`}>
                  {log.detections && log.detections.length > 0 && !log.detections.includes('no_threats')
                    ? `${Array.isArray(log.detections) ? log.detections.length : 0} Detection${Array.isArray(log.detections) && log.detections.length > 1 ? 's' : ''}`
                    : 'No Threats'}
                </span>
                <span className={`flex items-center space-x-1 text-xs ${
                  theme === 'dark' ? 'text-slate-400' : 'text-slate-500'
                }`}>
                  <Clock size={12} />
                  <span>{formatDate(log.timestamp)}</span>
                </span>
              </div>
            </div>
            {/* Small annotated image thumbnail on card right */}
            {log.annotated_path && (
              <div className="ml-4 w-20 h-20 rounded overflow-hidden border border-cyan-500/20 hidden sm:block bg-black/10">
                <img
                  src={`http://localhost:5000/detect_download?path=${encodeURIComponent(log.annotated_path)}`}
                  alt="annotated"
                  className="w-full h-full object-contain"
                  onError={(e) => { e.currentTarget.style.display = 'none'; }}
                />
              </div>
            )}
          </div>

          <button
            onClick={() => toggleExpand(index)}
            className={`ml-4 p-2 rounded-lg ${
              theme === 'dark' ? 'hover:bg-cyan-600/20' : 'hover:bg-blue-100'
            }`}
          >
            {isExpanded ? (
              <ChevronUp size={18} className={theme === 'dark' ? 'text-cyan-300' : 'text-blue-600'} />
            ) : (
              <ChevronDown size={18} className={theme === 'dark' ? 'text-cyan-300' : 'text-blue-600'} />
            )}
          </button>
        </div>

        {/* Expanded Detection Details */}
        {isExpanded && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            className={`mt-4 pt-4 border-t ${
              theme === 'dark' ? 'border-cyan-500/20' : 'border-slate-200'
            }`}
          >
            <h4 className={`text-sm font-semibold mb-3 ${
              theme === 'dark' ? 'text-cyan-200' : 'text-slate-700'
            }`}>
              Detection Details
            </h4>
            {displayNames.length > 0 ? (
              <div className="space-y-2">
                {/* Prefer human-readable labels if provided */}
                {displayNames.map((labelOrDet, idx) => (
                  <div
                    key={idx}
                    className={`p-3 rounded-lg flex items-center justify-between ${
                      theme === 'dark' ? 'bg-deepSea-700/50' : 'bg-slate-50'
                    }`}
                  >
                    <span className={`font-medium ${theme === 'dark' ? 'text-cyan-200' : 'text-slate-700'}`}>
                      {labelOrDet}
                    </span>
                    {log.confidence_scores && Number.isFinite(log.confidence_scores[idx]) && (
                      <span className={`text-sm ${theme === 'dark' ? 'text-slate-400' : 'text-slate-500'}`}>
                        Confidence: {(log.confidence_scores[idx] * 100).toFixed(1)}%
                      </span>
                    )}
                  </div>
                ))}

                {/* Annotated detection image preview */}
                {log.annotated_path && (
                  <div className={`mt-4 pt-4 border-t ${theme === 'dark' ? 'border-cyan-500/20' : 'border-slate-200'}`}>
                    <h5 className={`text-sm font-semibold mb-2 ${theme === 'dark' ? 'text-cyan-200' : 'text-slate-700'}`}>Annotated Image</h5>
                    <div className="w-full rounded-lg overflow-hidden border border-cyan-500/20 h-64 flex items-center justify-center bg-black/10">
                      <img
                        src={`http://localhost:5000/detect_download?path=${encodeURIComponent(log.annotated_path)}`}
                        alt="annotated"
                        className="max-h-64 w-auto object-contain"
                        onError={(e) => { e.currentTarget.style.display = 'none'; }}
                      />
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <p className={`text-sm ${theme === 'dark' ? 'text-slate-400' : 'text-slate-500'}`}>
                No threats detected in this scan
              </p>
            )}
          </motion.div>
        )}
      </motion.div>
    );
  };

  const currentLogs = activeTab === 'enhancement' ? enhancementLogs : detectionLogs;
  const displayLogs = filteredLogs(currentLogs);

  return (
    <div className={`min-h-screen ${theme === 'dark' ? 'bg-deepSea-900' : 'bg-gray-50'}`}>
      <div className="container mx-auto px-6 py-8">
        {/* Back to Dashboard */}
        <div className="mb-4">
          <button className="btn-secondary" onClick={() => navigate('/dashboard')}>
            Back to Home
          </button>
        </div>
        {/* Header */}
        <motion.div
          initial={{ opacity: 0, y: -20 }}
          animate={{ opacity: 1, y: 0 }}
          className="mb-8"
        >
          <h1 className={`text-3xl font-bold mb-2 ${theme === 'dark' ? 'text-cyan-100' : 'text-slate-800'}`}>
            History & Logs
          </h1>
          <p className={`${theme === 'dark' ? 'text-slate-400' : 'text-slate-600'}`}>
            Track all your image enhancement and threat detection activities
          </p>
        </motion.div>

        {/* Tabs */}
        <div className="flex space-x-2 mb-6">
          <button
            onClick={() => setActiveTab('enhancement')}
            className={`px-6 py-3 rounded-lg font-medium transition-all duration-300 ${
              activeTab === 'enhancement'
                ? theme === 'dark'
                  ? 'bg-cyan-600 text-white shadow-lg'
                  : 'bg-blue-600 text-white shadow-lg'
                : theme === 'dark'
                  ? 'bg-deepSea-800 text-slate-400 hover:bg-deepSea-700'
                  : 'bg-white text-slate-600 hover:bg-slate-100'
            }`}
          >
            <div className="flex items-center space-x-2">
              <TrendingUp size={18} />
              <span>Enhancement Logs</span>
              {enhancementLogs.length > 0 && (
                <span className={`px-2 py-0.5 rounded-full text-xs ${
                  activeTab === 'enhancement'
                    ? 'bg-white/20'
                    : theme === 'dark'
                      ? 'bg-cyan-600/20 text-cyan-300'
                      : 'bg-blue-100 text-blue-600'
                }`}>
                  {enhancementLogs.length}
                </span>
              )}
            </div>
          </button>

          <button
            onClick={() => setActiveTab('detection')}
            className={`px-6 py-3 rounded-lg font-medium transition-all duration-300 ${
              activeTab === 'detection'
                ? theme === 'dark'
                  ? 'bg-cyan-600 text-white shadow-lg'
                  : 'bg-blue-600 text-white shadow-lg'
                : theme === 'dark'
                  ? 'bg-deepSea-800 text-slate-400 hover:bg-deepSea-700'
                  : 'bg-white text-slate-600 hover:bg-slate-100'
            }`}
          >
            <div className="flex items-center space-x-2">
              <AlertCircle size={18} />
              <span>Detection Logs</span>
              {detectionLogs.length > 0 && (
                <span className={`px-2 py-0.5 rounded-full text-xs ${
                  activeTab === 'detection'
                    ? 'bg-white/20'
                    : theme === 'dark'
                      ? 'bg-cyan-600/20 text-cyan-300'
                      : 'bg-blue-100 text-blue-600'
                }`}>
                  {detectionLogs.length}
                </span>
              )}
            </div>
          </button>
        </div>

        {/* Search Bar */}
        <div className="mb-6">
          <div className="relative">
            <Search
              size={20}
              className={`absolute left-4 top-1/2 transform -translate-y-1/2 ${
                theme === 'dark' ? 'text-slate-400' : 'text-slate-500'
              }`}
            />
            <input
              type="text"
              placeholder="Search by image name..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className={`w-full pl-12 pr-4 py-3 rounded-lg border ${
                theme === 'dark'
                  ? 'bg-deepSea-800 border-cyan-500/20 text-cyan-100 placeholder-slate-400'
                  : 'bg-white border-slate-200 text-slate-800 placeholder-slate-400'
              } focus:outline-none focus:ring-2 focus:ring-cyan-500/50`}
            />
          </div>
        </div>

        {/* Error Message */}
        {error && (
          <div className="mb-6 p-4 rounded-lg bg-red-500/20 border border-red-500/30 text-red-300">
            {error}
          </div>
        )}

        {/* Loading State */}
        {loading ? (
          <div className="flex justify-center items-center py-12">
            <div className="animate-spin rounded-full h-12 w-12 border-4 border-cyan-500 border-t-transparent"></div>
          </div>
        ) : displayLogs.length === 0 ? (
          <motion.div
            initial={{ opacity: 0, scale: 0.9 }}
            animate={{ opacity: 1, scale: 1 }}
            className={`text-center py-12 rounded-lg border ${
              theme === 'dark'
                ? 'bg-deepSea-800/50 border-cyan-500/20'
                : 'bg-white border-slate-200'
            }`}
          >
            <div className={`text-6xl mb-4 ${theme === 'dark' ? 'text-cyan-600/20' : 'text-slate-300'}`}>
              {activeTab === 'enhancement' ? '📊' : '🔍'}
            </div>
            <h3 className={`text-xl font-semibold mb-2 ${theme === 'dark' ? 'text-cyan-100' : 'text-slate-800'}`}>
              No {activeTab} logs yet
            </h3>
            <p className={`${theme === 'dark' ? 'text-slate-400' : 'text-slate-600'}`}>
              Your {activeTab} history will appear here once you start processing images
            </p>
          </motion.div>
        ) : (
          <div className="space-y-4">
            {displayLogs.map((log, index) => 
              activeTab === 'enhancement' 
                ? renderEnhancementCard(log, index)
                : renderDetectionCard(log, index)
            )}
          </div>
        )}
      </div>
    </div>
  );
};

export default HistoryPage;
