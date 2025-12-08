import React, { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { User, Mail, Lock, Phone, MapPin, Calendar, Camera, ArrowLeft, Save } from 'lucide-react';
import Navigation from '../components/Navigation';
import { useTheme } from '../contexts/ThemeContext';
import { useNavigate } from 'react-router-dom';

const API_BASE_URL = process.env.REACT_APP_API_BASE_URL || 'http://localhost:5000';

const UpdateProfilePage = () => {
  const { theme } = useTheme();
  const navigate = useNavigate();
  const [isLoading, setIsLoading] = useState(false);
  const [userData, setUserData] = useState(null);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [profileData, setProfileData] = useState({
    email: ''
  });

  useEffect(() => {
    // Get user from localStorage
    const storedUser = localStorage.getItem('user');
    if (!storedUser) {
      navigate('/');
      return;
    }
    
    const user = JSON.parse(storedUser);
    setUserData(user);
    setProfileData({
      email: user.email || ''
    });
  }, [navigate]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setIsLoading(true);
    setError('');
    setSuccess('');
    
    try {
      const response = await fetch(`${API_BASE_URL}/profile/${userData.username}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: profileData.email.trim()
        }),
      });
      
      const payload = await response.json().catch(() => ({}));
      
      if (!response.ok) {
        setError(payload?.message || 'Failed to update profile');
        setIsLoading(false);
        return;
      }
      
      // Update localStorage with new email
      const updatedUser = { ...userData, email: profileData.email.trim() };
      localStorage.setItem('user', JSON.stringify(updatedUser));
      setUserData(updatedUser);
      
      setSuccess('Profile updated successfully!');
      setIsLoading(false);
      
      setTimeout(() => {
        navigate('/dashboard');
      }, 1500);
    } catch (error) {
      setError('Unable to reach the server. Please try again later.');
      setIsLoading(false);
    }
  };

  const handleInputChange = (field, value) => {
    setProfileData(prev => ({ ...prev, [field]: value }));
  };

  if (!userData) {
    return (
      <div className={`min-h-screen flex items-center justify-center ${
        theme === 'dark' ? 'bg-underwater-gradient' : 'bg-gray-50'
      }`}>
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-cyan-500 mx-auto mb-4"></div>
          <p className={theme === 'dark' ? 'text-cyan-300' : 'text-slate-600'}>Loading...</p>
        </div>
      </div>
    );
  }

  return (
    <div className={`min-h-screen ${
      theme === 'dark' 
        ? 'bg-underwater-gradient' 
        : 'bg-gray-50'
    }`}>
      <Navigation />
      
      <div className="max-w-4xl mx-auto px-4 py-8">
        {/* Header */}
        <motion.div
          className="flex items-center mb-8"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6 }}
        >
          <motion.button
            onClick={() => navigate('/dashboard')}
            className={`mr-4 p-2 rounded-lg transition-colors ${
              theme === 'dark'
                ? 'hover:bg-cyan-600/20 text-cyan-300'
                : 'hover:bg-slate-100 text-slate-600'
            }`}
            whileHover={{ scale: 1.05 }}
            whileTap={{ scale: 0.95 }}
          >
            <ArrowLeft size={20} />
          </motion.button>
          
          <div>
            <h1 className={`text-3xl font-bold ${
              theme === 'dark' ? 'text-cyan-100' : 'text-slate-800'
            }`}>Update Profile</h1>
            <p className={`mt-2 ${
              theme === 'dark' ? 'text-cyan-300/70' : 'text-slate-600'
            }`}>Manage your account information and preferences</p>
          </div>
        </motion.div>

        <div className="grid lg:grid-cols-3 gap-8">
          {/* Profile Photo Section */}
          <motion.div
            className="lg:col-span-1"
            initial={{ opacity: 0, x: -20 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.2, duration: 0.6 }}
          >
            <div className="underwater-card p-6 text-center">
              <div className="relative inline-block mb-6">
                <div className="w-32 h-32 bg-gradient-to-r from-cyan-600 to-ocean-600 rounded-full flex items-center justify-center text-white text-4xl font-bold shadow-glow">
                  {userData.username.substring(0, 2).toUpperCase()}
                </div>
                <motion.button
                  className={`absolute bottom-2 right-2 w-8 h-8 rounded-full flex items-center justify-center ${
                    theme === 'dark'
                      ? 'bg-cyan-600 hover:bg-cyan-700 text-white'
                      : 'bg-blue-600 hover:bg-blue-700 text-white'
                  }`}
                  whileHover={{ scale: 1.1 }}
                  whileTap={{ scale: 0.9 }}
                >
                  <Camera size={14} />
                </motion.button>
              </div>
              <h3 className={`text-xl font-semibold ${
                theme === 'dark' ? 'text-cyan-100' : 'text-slate-800'
              }`}>
                {userData.username}
              </h3>
              <p className={`${
                theme === 'dark' ? 'text-cyan-300/70' : 'text-slate-600'
              }`}>
                {userData.email}
              </p>
            </div>
          </motion.div>

          {/* Form Section */}
          <motion.div
            className="lg:col-span-2"
            initial={{ opacity: 0, x: 20 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.4, duration: 0.6 }}
          >
            <div className="underwater-card p-6">
              <form onSubmit={handleSubmit} className="space-y-6">
                {/* User Information */}
                <div>
                  <h3 className={`text-lg font-semibold mb-4 ${
                    theme === 'dark' ? 'text-cyan-100' : 'text-slate-800'
                  }`}>Account Information</h3>
                  
                  <div className="space-y-4">
                    <div>
                      <label className={`block text-sm font-medium mb-2 ${
                        theme === 'dark' ? 'text-cyan-300/80' : 'text-slate-600'
                      }`}>
                        <User size={16} className="inline mr-2" />
                        Username
                      </label>
                      <input
                        type="text"
                        value={userData.username}
                        className="w-full input-underwater bg-gray-600/30 cursor-not-allowed"
                        disabled
                        readOnly
                      />
                      <p className={`text-xs mt-1 ${
                        theme === 'dark' ? 'text-cyan-400/60' : 'text-slate-500'
                      }`}>Username cannot be changed</p>
                    </div>
                    
                    <div>
                      <label className={`block text-sm font-medium mb-2 ${
                        theme === 'dark' ? 'text-cyan-300/80' : 'text-slate-600'
                      }`}>
                        <Mail size={16} className="inline mr-2" />
                        Email Address
                      </label>
                      <input
                        type="email"
                        value={profileData.email}
                        onChange={(e) => handleInputChange('email', e.target.value)}
                        className="w-full input-underwater"
                        required
                      />
                    </div>
                  </div>
                </div>

                {/* Messages */}
                {(error || success) && (
                  <div className="space-y-2">
                    {error && (
                      <div className="p-3 rounded-lg bg-rose-500/20 border border-rose-500/30">
                        <p className="text-sm text-rose-300">{error}</p>
                      </div>
                    )}
                    {success && (
                      <div className="p-3 rounded-lg bg-green-500/20 border border-green-500/30">
                        <p className="text-sm text-green-300">{success}</p>
                      </div>
                    )}
                  </div>
                )}

                {/* Submit Buttons */}
                <div className="flex justify-end space-x-4 pt-6 border-t border-cyan-500/20">
                  <motion.button
                    type="button"
                    onClick={() => navigate('/dashboard')}
                    className="btn-secondary"
                    whileHover={{ scale: 1.02 }}
                    whileTap={{ scale: 0.98 }}
                  >
                    Cancel
                  </motion.button>
                  
                  <motion.button
                    type="submit"
                    disabled={isLoading}
                    className="btn-primary flex items-center space-x-2"
                    whileHover={{ scale: 1.02 }}
                    whileTap={{ scale: 0.98 }}
                  >
                    {isLoading ? (
                      <>
                        <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white"></div>
                        <span>Updating...</span>
                      </>
                    ) : (
                      <>
                        <Save size={16} />
                        <span>Update Profile</span>
                      </>
                    )}
                  </motion.button>
                </div>
              </form>
            </div>
          </motion.div>
        </div>
      </div>
    </div>
  );
};

export default UpdateProfilePage;