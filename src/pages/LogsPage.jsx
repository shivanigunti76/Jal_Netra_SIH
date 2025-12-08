// ...existing code...
import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { FileText, Calendar, Shield, Clock, MapPin, AlertTriangle, X, Eye, Image as ImageIcon } from 'lucide-react';
import Navigation from '../components/Navigation';
import { useTheme } from '../contexts/ThemeContext';
import axios from 'axios';

const LogsPage = () => {
  const { theme } = useTheme();
  const [selectedTrip, setSelectedTrip] = useState(null);
  const [roverTrips, setRoverTrips] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    const fetchTrips = async () => {
      try {
        setLoading(true);
        setError(null);
        const res = await axios.get(`${process.env.REACT_APP_API_BASE}/api/rover-trips`);
        // normalize startTime to Date and keep videoDuration as-is
        const normalized = (res.data || []).map(t => ({
          ...t,
          startTime: t.startTime ? new Date(t.startTime) : null,
          videoDuration: t.videoDuration ?? '',
        }));
        setRoverTrips(normalized);
      } catch (e) {
        setError(e.response?.data?.message || e.message);
      } finally {
        setLoading(false);
      }
    };
    fetchTrips();
  }, []);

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
          <div className="overflow-x-auto">
            <table className="min-w-full bg-white border border-gray-200 rounded-lg">
              <thead className={`${theme === 'dark' ? 'bg-slate-800 text-cyan-300' : 'bg-gray-100 text-gray-700'}`}>
                <tr>
                  <th className="px-4 py-2 text-left">Trip Number</th>
                  <th className="px-4 py-2 text-left">Details</th>
                  <th className="px-4 py-2 text-left">Threat Detected</th>
                  <th className="px-4 py-2 text-left">Start Time</th>
                  <th className="px-4 py-2 text-left">Video Duration</th>
                </tr>
              </thead>
              <tbody>
                {roverTrips.map((trip, index) => (
                  <tr
                    key={trip.tripNumber}
                    className={`${index % 2 === 0 ? (theme === 'dark' ? 'bg-slate-700' : 'bg-gray-50') : ''}`}
                  >
                    <td className="px-4 py-2">{trip.tripNumber}</td>
                    <td className="px-4 py-2">
                      <button
                        onClick={() => setSelectedTrip(trip)}
                        className="btn-secondary text-sm inline-flex items-center gap-1"
                      >
                        <Eye size={14} />
                        Details
                      </button>
                    </td>
                    <td className="px-4 py-2">{trip.threatDetected ? 'Yes' : 'No'}</td>
                    <td className="px-4 py-2">
                      {trip.startTime
                        ? `${trip.startTime.toLocaleDateString()} ${trip.startTime.toLocaleTimeString()}`
                        : '-'}
                    </td>
                    <td className="px-4 py-2">{trip.videoDuration || '-'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Threat Details Modal */}
      <AnimatePresence>
        {selectedTrip && (
          <motion.div
            className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
          >
            <motion.div
              className="underwater-card max-w-lg w-full max-h-[80vh] overflow-y-auto"
              initial={{ scale: 0.9, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.9, opacity: 0 }}
            >
              <div className="p-6">
                <div className="flex justify-between items-start mb-4">
                  <h2 className={`text-xl font-bold ${theme === 'dark' ? 'text-cyan-100' : 'text-slate-800'}`}>
                    Trip {selectedTrip.tripNumber} - Details
                  </h2>
                  <button onClick={() => setSelectedTrip(null)} className="btn-secondary p-2">
                    <X size={20} />
                  </button>
                </div>
                <div>
                  {selectedTrip.threatDetected ? (
                    <div>
                      <h4 className={`font-medium mb-2 ${theme === 'dark' ? 'text-cyan-300' : 'text-slate-700'}`}>
                        Threat Image:
                      </h4>
                      {selectedTrip.threatImage ? (
                        <img
                          src={selectedTrip.threatImage}
                          alt={`Threat detected in trip ${selectedTrip.tripNumber}`}
                          className="w-full h-auto rounded-lg border border-gray-300"
                        />
                      ) : (
                        <p className={`${theme === 'dark' ? 'text-cyan-300/70' : 'text-slate-600'}`}>
                          Threat detected, but no image available.
                        </p>
                      )}
                    </div>
                  ) : (
                    <p className={`${theme === 'dark' ? 'text-cyan-300/70' : 'text-slate-600'}`}>
                      No threats detected.
                    </p>
                  )}
                  <div className="mt-4 text-sm">
                    <p className={`${theme === 'dark' ? 'text-cyan-300/70' : 'text-slate-600'}`}>
                      Start Time: {selectedTrip.startTime
                        ? `${selectedTrip.startTime.toLocaleDateString()} ${selectedTrip.startTime.toLocaleTimeString()}`
                        : '-'}
                    </p>
                    <p className={`${theme === 'dark' ? 'text-cyan-300/70' : 'text-slate-600'}`}>
                      Video Duration: {selectedTrip.videoDuration || '-'}
                    </p>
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
