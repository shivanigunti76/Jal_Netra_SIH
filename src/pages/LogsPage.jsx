// ...existing code...
import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { FileText, Calendar, Clock, AlertTriangle, X, Eye } from 'lucide-react';
import Navigation from '../components/Navigation';
import { useTheme } from '../contexts/ThemeContext';
import axios from 'axios';
import { useLocation } from 'react-router-dom';

const LogsPage = () => {
  const { theme } = useTheme();
  const [selectedTrip, setSelectedTrip] = useState(null);
  const [roverTrips, setRoverTrips] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [highlightTrip, setHighlightTrip] = useState(null);
  const location = useLocation();

  useEffect(() => {
    const fetchTrips = async () => {
      try {
        setLoading(true);
        setError(null);
        const base = process.env.REACT_APP_API_BASE || process.env.REACT_APP_API_URL || 'http://127.0.0.1:5000';
        const res = await axios.get(`${base}/api/rover-trips`);
        const raw = Array.isArray(res.data) ? res.data : [];
        const mapped = raw.map(t => {
          const ts = t.startTime || t.timestamp;
          const timestamp = ts ? new Date(ts) : null;
          const threatsDetected = typeof t.threatsDetected === 'number'
            ? t.threatsDetected
            : (Array.isArray(t.threatDetails) ? t.threatDetails.length : (t.threatDetected ? 1 : 0));
          return {
            id: t.tripNumber || t.id || String(Math.random()).slice(2),
            tripNumber: t.tripNumber || null,
            tripName: t.tripName || (t.tripNumber ? `Trip ${t.tripNumber}` : 'Trip'),
            threatsDetected,
            videoTime: t.videoDuration || '-',
            timestamp,
            threatDetails: Array.isArray(t.threatDetails) ? t.threatDetails : (t.threatDetected ? ['Threat detected'] : []),
          };
        });
        setRoverTrips(mapped);
      } catch (e) {
        setError(e.response?.data?.message || e.message);
      } finally {
        setLoading(false);
      }
    };
    fetchTrips();
  }, []);

  // Read query param and set highlight target
  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const trip = params.get('trip');
    if (trip) setHighlightTrip(trip);
  }, [location.search]);

  // Scroll to highlighted trip when data loads
  useEffect(() => {
    if (!highlightTrip || loading) return;
    const el = document.getElementById(`trip-${highlightTrip}`);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  }, [highlightTrip, loading]);

  return (
    <div className={`min-h-screen ${theme === 'dark' ? 'bg-slate-900' : 'bg-gray-50'}`}>
      <Navigation />
      <div className="max-w-7xl mx-auto px-4 py-8">
        {loading && (
          <div className={`text-center ${theme === 'dark' ? 'text-cyan-200/70' : 'text-slate-600'}`}>
            Loading trips...
          </div>
        )}
        {error && (
          <div className="text-center text-red-500">
            {error}
          </div>
        )}
        {!loading && !error && (
          <>
            <motion.div
              className="text-center mb-8"
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.6 }}
            >
              <h1 className={`text-title font-bold mb-4 ${
                theme === 'dark' ? 'text-cyan-100 text-glow' : 'text-slate-900'
              }`}>
                Rover Trip Logs
              </h1>
              <p className={`${theme === 'dark' ? 'text-cyan-200/70' : 'text-slate-600'}`}>
                Critical rover missions with threat detection
              </p>
            </motion.div>

            <motion.div
              className="space-y-3"
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.2, duration: 0.6 }}
            >
              {roverTrips.map((trip, index) => (
                <motion.div
                  key={trip.id}
                  id={trip.tripNumber ? `trip-${trip.tripNumber}` : undefined}
                  className={`p-5 rounded-xl border shadow-md ${theme === 'dark' ? 'bg-slate-900 border-slate-700' : 'bg-white border-slate-200'} ${highlightTrip && trip.tripNumber === highlightTrip ? (theme === 'dark' ? 'ring-2 ring-cyan-500' : 'ring-2 ring-blue-500') : ''}`}
                  initial={{ opacity: 0, x: -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: 0.4 + index * 0.1, duration: 0.5 }}
                >
                  <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-3">
                    {/* Left: Title + ID */}
                    <div className="flex items-center gap-3 min-w-0">
                      <FileText className={`${theme === 'dark' ? 'text-cyan-400' : 'text-blue-600'}`} size={20} />
                      <div className="min-w-0">
                        <h3 className={`truncate text-base font-semibold ${theme === 'dark' ? 'text-cyan-100' : 'text-slate-800'}`}>{trip.tripName}</h3>
                        {trip.tripNumber && (
                          <div className={`truncate text-xs ${theme === 'dark' ? 'text-cyan-300/70' : 'text-slate-500'}`}>ID: {trip.tripNumber}</div>
                        )}
                      </div>
                    </div>

                    {/* Middle: Inline meta */}
                    <div className="flex items-center gap-4 text-sm">
                      <span className="flex items-center gap-1">
                        <Clock className={`${theme === 'dark' ? 'text-cyan-400' : 'text-slate-500'}`} size={14} />
                        <span className={`${theme === 'dark' ? 'text-cyan-300/80' : 'text-slate-600'}`}>{trip.videoTime}</span>
                      </span>
                      <span className={`${theme === 'dark' ? 'text-slate-500' : 'text-slate-300'}`}>•</span>
                      <span className="flex items-center gap-1">
                        <Calendar className={`${theme === 'dark' ? 'text-cyan-400' : 'text-slate-500'}`} size={14} />
                        <span className={`${theme === 'dark' ? 'text-cyan-300/80' : 'text-slate-600'}`}>
                          {trip.timestamp ? `${trip.timestamp.toLocaleDateString()} ${trip.timestamp.toLocaleTimeString()}` : '-'}
                        </span>
                      </span>
                    </div>

                    {/* Right: Status + Action */}
                    <div className="flex items-center gap-3">
                      {trip.threatsDetected > 0 ? (
                        <div className={`flex items-center gap-1.5 ${trip.threatsDetected <= 2 ? 'text-orange-500' : 'text-red-500'}`}>
                          <AlertTriangle size={14} />
                          <span className="text-sm font-medium">{trip.threatsDetected} Threat(s)</span>
                        </div>
                      ) : (
                        <div className={`px-2.5 py-1 rounded-full text-xs font-medium ${theme === 'dark' ? 'bg-emerald-800 text-emerald-100' : 'bg-emerald-100 text-emerald-700'}`}>
                          Threat not detected
                        </div>
                      )}
                      <button
                        onClick={() => setSelectedTrip(trip)}
                        className="btn-secondary text-sm px-3 py-1.5"
                      >
                        <Eye className="inline mr-1" size={13} />
                        View
                      </button>
                    </div>
                  </div>
                </motion.div>
              ))}
            </motion.div>
          </>
        )}
      </div>

      {/* Trip Detail Modal */}
      <AnimatePresence>
        {selectedTrip && (
          <motion.div
            className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
          >
            <motion.div
              className={`max-w-2xl w-full max-h-[80vh] overflow-y-auto rounded-xl border shadow-2xl ${theme === 'dark' ? 'bg-slate-900 border-slate-700' : 'bg-white border-slate-200'}`}
              initial={{ scale: 0.9, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.9, opacity: 0 }}
            >
              <div className="p-6">
                <div className="flex justify-between items-start mb-4">
                  <h2 className={`text-xl font-bold ${theme === 'dark' ? 'text-cyan-100' : 'text-slate-800'}`}>{selectedTrip.tripName} - Detailed Report</h2>
                  <button onClick={() => setSelectedTrip(null)} className="btn-secondary p-2"><X size={20} /></button>
                </div>
                <div className="space-y-4">
                  <div className="grid md:grid-cols-2 gap-4 text-sm">
                    <div>
                      <span className={`font-medium ${theme === 'dark' ? 'text-cyan-300' : 'text-slate-700'}`}>Start Time:</span>
                      <p className={`${theme === 'dark' ? 'text-cyan-100' : 'text-slate-600'}`}>
                        {selectedTrip.timestamp ? `${selectedTrip.timestamp.toLocaleDateString()} ${selectedTrip.timestamp.toLocaleTimeString()}` : '-'}
                      </p>
                    </div>
                    <div>
                      <span className={`font-medium ${theme === 'dark' ? 'text-cyan-300' : 'text-slate-700'}`}>Video Duration:</span>
                      <p className={`${theme === 'dark' ? 'text-cyan-100' : 'text-slate-600'}`}>{selectedTrip.videoTime}</p>
                    </div>
                  </div>
                  <div>
                    <h4 className={`font-medium mb-2 ${theme === 'dark' ? 'text-cyan-300' : 'text-slate-700'}`}>
                      Threats Detected ({selectedTrip.threatsDetected}):
                    </h4>
                    {selectedTrip.threatDetails.length > 0 ? (
                      <ul className="space-y-2">
                        {selectedTrip.threatDetails.map((threat, index) => (
                          <li key={index} className="flex items-start space-x-2 text-sm">
                            <AlertTriangle size={16} className="text-red-500 mt-0.5 flex-shrink-0" />
                            <span className={`${theme === 'dark' ? 'text-cyan-100' : 'text-slate-700'}`}>{threat}</span>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <div className={`p-3 rounded-lg border ${theme === 'dark' ? 'bg-slate-800 text-slate-200 border-slate-700' : 'bg-slate-50 text-slate-700 border-slate-200'}`}>
                        No threats detected in this trip.
                      </div>
                    )}
                  </div>
                </div>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};

export default LogsPage;
