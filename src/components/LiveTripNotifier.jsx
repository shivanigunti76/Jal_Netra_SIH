import React, { useEffect, useRef, useState } from 'react';
import { Bell, X, Eye } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useTheme } from '../contexts/ThemeContext';
import axios from 'axios';

const LiveTripNotifier = () => {
  const [event, setEvent] = useState(null);
  const [visible, setVisible] = useState(false);
  const [progress, setProgress] = useState(100); // percent
  const navigate = useNavigate();
  const { theme } = useTheme();

  const lastSeenRef = useRef(null);
  const closeTimeoutRef = useRef(null);
  const progressTimerRef = useRef(null);
  const DURATION_MS = Math.max(1000, Number(process.env.REACT_APP_TRIP_TOAST_MS || 12000)); // auto-close duration
  const POLL_MS = Math.max(5000, Number(process.env.REACT_APP_TRIP_POLL_MS || 30000)); // fallback poll interval

  useEffect(() => {
    const base = process.env.REACT_APP_API_BASE || process.env.REACT_APP_API_URL || 'http://127.0.0.1:5000';
    const url = `${base}/api/rover-trips/events`;
    let es;
    let pollTimer;
    const errorCountRef = { current: 0 };
    try {
      es = new EventSource(url, { withCredentials: false });
      es.onopen = () => {
        // Connected to SSE
        // console.log('SSE connected');
        // If we had started polling due to errors, stop it now
        if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
        errorCountRef.current = 0;
      };
      es.onmessage = (msg) => {
        try {
          const data = JSON.parse(msg.data);
          setEvent(data);
          setVisible(true);
          setProgress(100);
          if (data && data.tripNumber) lastSeenRef.current = data.tripNumber;
        } catch (e) {
          // ignore parse errors
        }
      };
      es.onerror = () => {
        // Allow EventSource to auto-reconnect; only fallback if errors persist
        errorCountRef.current += 1;
        if (errorCountRef.current < 3) {
          return; // transient error, keep SSE
        }
        // Fallback to polling if SSE repeatedly fails
        try { es.close(); } catch (e) {}
        const poll = async () => {
          try {
            const res = await axios.get(`${base}/api/rover-trips`);
            const trips = Array.isArray(res.data) ? res.data : [];
            // Sort by timestamp or startTime (desc)
            trips.sort((a,b) => new Date(b.startTime || b.timestamp || 0) - new Date(a.startTime || a.timestamp || 0));
            const newest = trips[0];
            if (!newest) return;
            if (lastSeenRef.current && newest.tripNumber === lastSeenRef.current) return;
            lastSeenRef.current = newest.tripNumber;
            setEvent({
              tripNumber: newest.tripNumber,
              tripName: newest.tripName,
              threatDetails: Array.isArray(newest.threatDetails) ? newest.threatDetails : [],
              startTime: newest.startTime || newest.timestamp,
              videoDuration: newest.videoDuration,
            });
            setVisible(true);
            setProgress(100);
          } catch (_) { /* ignore */ }
        };
        if (!pollTimer) {
          pollTimer = setInterval(poll, POLL_MS);
        }
      };
    } catch (e) {
      // EventSource not available
    }
    return () => {
      try { es && es.close(); } catch (e) {}
      if (pollTimer) clearInterval(pollTimer);
    };
  }, []);

  // Manage auto-close and progress bar when visible changes
  useEffect(() => {
    // Clear previous timers
    if (closeTimeoutRef.current) { clearTimeout(closeTimeoutRef.current); closeTimeoutRef.current = null; }
    if (progressTimerRef.current) { clearInterval(progressTimerRef.current); progressTimerRef.current = null; }

    if (!visible) return;

    const start = Date.now();
    setProgress(100);
    progressTimerRef.current = setInterval(() => {
      const elapsed = Date.now() - start;
      const pct = Math.max(0, 100 - (elapsed / DURATION_MS) * 100);
      setProgress(pct);
      if (pct <= 0) {
        clearInterval(progressTimerRef.current);
        progressTimerRef.current = null;
      }
    }, 50);

    closeTimeoutRef.current = setTimeout(() => {
      setVisible(false);
    }, DURATION_MS);

    return () => {
      if (closeTimeoutRef.current) { clearTimeout(closeTimeoutRef.current); closeTimeoutRef.current = null; }
      if (progressTimerRef.current) { clearInterval(progressTimerRef.current); progressTimerRef.current = null; }
    };
  }, [visible, event]);

  if (!visible || !event) return null;

  const onView = () => {
    setVisible(false);
    if (closeTimeoutRef.current) { clearTimeout(closeTimeoutRef.current); closeTimeoutRef.current = null; }
    if (progressTimerRef.current) { clearInterval(progressTimerRef.current); progressTimerRef.current = null; }
    if (event.tripNumber) {
      navigate(`/logs?trip=${encodeURIComponent(event.tripNumber)}`);
    } else {
      navigate('/logs');
    }
  };

  return (
    <div className="fixed bottom-4 right-4 z-50">
      <div className={`w-80 rounded-xl border shadow-xl overflow-hidden ${theme === 'dark' ? 'bg-slate-900 border-slate-700' : 'bg-white border-slate-200'}`}>
        <div className={`px-4 py-3 flex items-center justify-between ${theme === 'dark' ? 'bg-slate-800' : 'bg-slate-100'}`}>
          <div className="flex items-center gap-2">
            <Bell className={theme === 'dark' ? 'text-cyan-300' : 'text-blue-600'} size={18} />
            <span className={`text-sm font-semibold ${theme === 'dark' ? 'text-cyan-100' : 'text-slate-800'}`}>New Trip Logged</span>
          </div>
          <button className="p-1" onClick={() => setVisible(false)}>
            <X size={16} className={theme === 'dark' ? 'text-slate-300' : 'text-slate-600'} />
          </button>
        </div>
        <div className="px-4 py-3 space-y-1">
          <div className={`text-sm ${theme === 'dark' ? 'text-cyan-100' : 'text-slate-800'}`}>
            {event.tripName || `Trip ${event.tripNumber || ''}`}
          </div>
          <div className={`text-xs ${theme === 'dark' ? 'text-cyan-300/70' : 'text-slate-600'}`}>
            {event.startTime ? new Date(event.startTime).toLocaleString() : 'Just now'}
          </div>
          <div className={`text-xs ${theme === 'dark' ? 'text-cyan-300/70' : 'text-slate-600'}`}>
            Duration: {event.videoDuration || '-'}
          </div>
          {Array.isArray(event.threatDetails) && event.threatDetails.length > 0 ? (
            <div className={`text-xs ${theme === 'dark' ? 'text-red-300' : 'text-red-700'}`}>
              {event.threatDetails.length} threat(s)
            </div>
          ) : (
            <div className={`text-xs ${theme === 'dark' ? 'text-emerald-300' : 'text-emerald-700'}`}>
              Threat not detected
            </div>
          )}
          <div className="pt-2 flex justify-end">
            <button onClick={onView} className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-md text-sm font-medium ${theme === 'dark' ? 'bg-cyan-700 hover:bg-cyan-600 text-white' : 'bg-blue-600 hover:bg-blue-700 text-white'}`}>
              <Eye size={14} /> View
            </button>
          </div>
        </div>
        {/* Countdown bar */}
        <div className={`${theme === 'dark' ? 'bg-slate-800' : 'bg-slate-100'}`}>
          <div
            className={`${theme === 'dark' ? 'bg-cyan-500' : 'bg-blue-600'}`}
            style={{ width: `${progress}%`, height: '3px', transition: 'width 50ms linear' }}
          />
        </div>
      </div>
    </div>
  );
};

export default LiveTripNotifier;
