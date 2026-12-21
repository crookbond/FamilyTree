import React, { useState } from 'react';
import { Person } from '../types/Person';
import { personAPI } from '../services/api';
import './PhotoUpload.css';

interface PhotoUploadProps {
  person: Person;
  onPhotoUpdated: (photoUrl: string) => void;
}

const PhotoUpload: React.FC<PhotoUploadProps> = ({ person, onPhotoUpdated }) => {
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState('');
  const [photoUrl, setPhotoUrl] = useState(person.photoUrl || '');
  const [showModal, setShowModal] = useState(false);

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    // Validate file type
    if (!file.type.startsWith('image/')) {
      setError('Please select an image file');
      return;
    }

    // Validate file size (max 5MB)
    if (file.size > 5 * 1024 * 1024) {
      setError('Image size must be less than 5MB');
      return;
    }

    setUploading(true);
    setError('');

    try {
      // Convert to base64 for simple storage
      const reader = new FileReader();
      reader.onloadend = async () => {
        const base64String = reader.result as string;

        // Update person with photo URL
        await personAPI.update(person.id, {
          photoUrl: base64String,
        });

        setPhotoUrl(base64String);
        onPhotoUpdated(base64String);
        setShowModal(false);
      };
      reader.readAsDataURL(file);
    } catch (err: any) {
      setError(err.response?.data?.error || 'Failed to upload photo');
    } finally {
      setUploading(false);
    }
  };

  const handleUrlSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setUploading(true);
    setError('');

    try {
      await personAPI.update(person.id, {
        photoUrl: photoUrl,
      });

      onPhotoUpdated(photoUrl);
      setShowModal(false);
    } catch (err: any) {
      setError(err.response?.data?.error || 'Failed to update photo');
    } finally {
      setUploading(false);
    }
  };

  const handleRemovePhoto = async () => {
    setUploading(true);
    setError('');

    try {
      await personAPI.update(person.id, {
        photoUrl: '',
      });

      setPhotoUrl('');
      onPhotoUpdated('');
      setShowModal(false);
    } catch (err: any) {
      setError(err.response?.data?.error || 'Failed to remove photo');
    } finally {
      setUploading(false);
    }
  };

  return (
    <>
      <button onClick={() => setShowModal(true)} className="btn-upload-photo">
        {person.photoUrl ? 'Change Photo' : 'Upload Photo'}
      </button>

      {showModal && (
        <div className="photo-modal-overlay" onClick={() => setShowModal(false)}>
          <div className="photo-modal" onClick={(e) => e.stopPropagation()}>
            <div className="photo-modal-header">
              <h3>Update Profile Photo</h3>
              <button
                className="modal-close"
                onClick={() => setShowModal(false)}
              >
                ×
              </button>
            </div>

            <div className="photo-modal-content">
              <div className="current-photo">
                {photoUrl ? (
                  <img src={photoUrl} alt="Profile" />
                ) : (
                  <div className="no-photo">
                    <span>
                      {person.firstName[0]}
                      {person.lastName[0]}
                    </span>
                  </div>
                )}
              </div>

              <div className="upload-options">
                <div className="upload-option">
                  <h4>Upload from Computer</h4>
                  <input
                    type="file"
                    id="file-upload"
                    accept="image/*"
                    onChange={handleFileChange}
                    disabled={uploading}
                    style={{ display: 'none' }}
                  />
                  <label htmlFor="file-upload" className="btn-file-upload">
                    {uploading ? 'Uploading...' : 'Choose File'}
                  </label>
                  <p className="upload-note">Max size: 5MB</p>
                </div>

                <div className="upload-divider">OR</div>

                <div className="upload-option">
                  <h4>Enter Photo URL</h4>
                  <form onSubmit={handleUrlSubmit}>
                    <input
                      type="url"
                      placeholder="https://example.com/photo.jpg"
                      value={photoUrl}
                      onChange={(e) => setPhotoUrl(e.target.value)}
                      className="url-input"
                      disabled={uploading}
                    />
                    <button
                      type="submit"
                      className="btn-url-submit"
                      disabled={uploading || !photoUrl}
                    >
                      {uploading ? 'Updating...' : 'Update Photo'}
                    </button>
                  </form>
                </div>

                {person.photoUrl && (
                  <>
                    <div className="upload-divider">OR</div>
                    <div className="upload-option">
                      <button
                        onClick={handleRemovePhoto}
                        className="btn-remove-photo"
                        disabled={uploading}
                      >
                        Remove Photo
                      </button>
                    </div>
                  </>
                )}
              </div>

              {error && <div className="photo-error">{error}</div>}
            </div>
          </div>
        </div>
      )}
    </>
  );
};

export default PhotoUpload;
