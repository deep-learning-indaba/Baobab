import React, { useState, useEffect, useCallback, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import CreatableSelect from 'react-select/lib/Creatable';
import { profileService } from '../../services/eventApp/profile.service';
import { fileService } from '../../services/file/file.service';
import { resizeImage } from '../../utils/imageResize';
import Avatar from '../../components/Avatar';

function extractHandle(url, pattern) {
  if (!url) return '';
  const match = url.match(pattern);
  return match ? match[1] : '';
}

function linksToHandles(l) {
  return {
    linkedin: extractHandle(l.linkedin, /linkedin\.com\/in\/([^/?#]+)/),
    twitter: extractHandle(l.twitter, /(?:twitter\.com|x\.com)\/@?([^/?#]+)/),
    scholar: extractHandle(l.scholar, /scholar\.google\.com\/citations\?(?:.*&)?user=([^&]+)/),
    website: l.website || '',
  };
}

function handlesToLinks(h) {
  const out = {};
  if (h.linkedin) out.linkedin = `https://linkedin.com/in/${h.linkedin}`;
  const tw = h.twitter ? h.twitter.replace(/^@/, '') : '';
  if (tw) out.twitter = `https://x.com/${tw}`;
  if (h.scholar) out.scholar = `https://scholar.google.com/citations?user=${h.scholar}`;
  if (h.website) out.website = h.website;
  return out;
}

function MyProfile(props) {
  const event = props.event;
  const { t } = useTranslation();

  const [profile, setProfile] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState(null);
  const [saveSuccess, setSaveSuccess] = useState(false);
  const [availableInterests, setAvailableInterests] = useState([]);

  const [headline, setHeadline] = useState('');
  const [about, setAbout] = useState('');
  const [pronouns, setPronouns] = useState('');
  const [namePronunciation, setNamePronunciation] = useState('');
  const [city, setCity] = useState('');
  const [country, setCountry] = useState('');
  const [affiliation, setAffiliation] = useState('');
  const [visibility, setVisibility] = useState('community');
  const [selectedInterests, setSelectedInterests] = useState([]);
  const [links, setLinks] = useState({ linkedin: '', twitter: '', scholar: '', website: '' });

  const [photoBusy, setPhotoBusy] = useState(false);
  const [photoError, setPhotoError] = useState('');
  const fileInputRef = useRef(null);

  const eventId = event && event.id;

  useEffect(function() {
    if (!eventId) {
      setIsLoading(false);
      return;
    }
    Promise.all([
      profileService.getMyProfile(eventId),
      profileService.getInterests(eventId),
    ]).then(function(results) {
      const profileResult = results[0];
      const interestsResult = results[1];
      if (profileResult.error) {
        setError(profileResult.error);
      } else {
        const p = profileResult.data;
        setProfile(p);
        setHeadline(p.headline || '');
        setAbout(p.about || '');
        setPronouns(p.pronouns || '');
        setNamePronunciation(p.name_pronunciation || '');
        setCity(p.city || '');
        setCountry(p.country || '');
        setAffiliation(p.affiliation || '');
        setVisibility(p.visibility || 'community');
        setSelectedInterests((p.interests || []).map(function(i) {
          return { value: i.id, label: i.name };
        }));
        setLinks(linksToHandles(p.links || {}));
      }
      if (!interestsResult.error) {
        setAvailableInterests((interestsResult.data || []).map(function(i) {
          return { value: i.id, label: i.name };
        }));
      }
      setIsLoading(false);
    });
  }, [eventId]);

  const handleLinkChange = useCallback(function(key, value) {
    setLinks(function(prev) {
      return Object.assign({}, prev, { [key]: value });
    });
  }, []);

  const handleInterestCreate = useCallback(function(inputValue) {
    profileService.createInterest(eventId, inputValue).then(function(result) {
      if (!result.error) {
        const newOpt = { value: result.data.id, label: result.data.name };
        setAvailableInterests(function(prev) { return prev.concat([newOpt]); });
        setSelectedInterests(function(prev) { return prev.concat([newOpt]); });
      }
    });
  }, [eventId]);

  // Only the photo fields are taken from the response, so unsaved edits to the text fields are kept.
  const applyPhotoResult = useCallback(function(result) {
    setPhotoBusy(false);
    if (result.error) {
      setPhotoError(result.error || t('Photo upload failed.'));
      return;
    }
    setProfile(function(prev) {
      return Object.assign({}, prev, {
        photo_url: result.data.photo_url,
        photo_removed_at: result.data.photo_removed_at,
      });
    });
  }, [t]);

  const handlePhotoPick = useCallback(function(e) {
    const file = e.target.files && e.target.files[0];
    e.target.value = '';
    if (!file) return;
    setPhotoError('');
    setPhotoBusy(true);
    resizeImage(file, { squareCrop: true, maxDimension: 512, quality: 0.85, rejectOnFailure: true })
      .then(function(resized) {
        return fileService.uploadFile(resized).then(function(response) {
          if (!response || !response.fileId) {
            setPhotoBusy(false);
            setPhotoError(t('Photo upload failed.'));
            return;
          }
          return profileService.updateMyProfile({ event_id: eventId, photo_url: response.fileId })
            .then(applyPhotoResult);
        });
      }, function() {
        setPhotoBusy(false);
        setPhotoError(t("We couldn't process this image. Try a JPEG or PNG."));
      })
      .catch(function() {
        setPhotoBusy(false);
        setPhotoError(t('Photo upload failed.'));
      });
  }, [eventId, t, applyPhotoResult]);

  const handlePhotoRemove = useCallback(function() {
    if (!window.confirm(t('Remove your profile photo?'))) return;
    setPhotoError('');
    setPhotoBusy(true);
    profileService.updateMyProfile({ event_id: eventId, photo_url: '' }).then(applyPhotoResult);
  }, [eventId, t, applyPhotoResult]);

  const handleSave = useCallback(function() {
    setIsSaving(true);
    setSaveSuccess(false);
    setError(null);
    const payload = {
      event_id: eventId,
      headline: headline,
      about: about,
      pronouns: pronouns,
      name_pronunciation: namePronunciation,
      city: city,
      country: country,
      affiliation: affiliation,
      visibility: visibility,
      interest_ids: selectedInterests.map(function(o) { return o.value; }),
      links: handlesToLinks(links),
    };
    profileService.updateMyProfile(payload).then(function(result) {
      setIsSaving(false);
      if (result.code === 'public_not_allowed') {
        setError(t('Only organisers can show their profile on the public organisers list.'));
        setVisibility(profile.visibility || 'community');
        setProfile(function(prev) { return { ...prev, can_be_public: false }; });
      } else if (result.error) {
        setError(result.error);
      } else {
        // Keep the photo fields from state: an upload may have finished while the save was in flight.
        setProfile(function(prev) {
          return { ...result.data, photo_url: prev.photo_url, photo_removed_at: prev.photo_removed_at };
        });
        setSaveSuccess(true);
        setTimeout(function() { setSaveSuccess(false); }, 3000);
      }
    });
  }, [eventId, headline, about, pronouns, namePronunciation, city, country, affiliation, visibility, selectedInterests, links, profile, t]);

  if (isLoading) {
    return (
      <div className="d-flex justify-content-center py-8">
        <div className="spinner-border" role="status">
          <span className="sr-only">{t('Loading...')}</span>
        </div>
      </div>
    );
  }

  return (
    <div className="w-full max-w-5xl mx-auto pt-6 space-y-6">
      <h1 className="text-2xl font-bold text-foreground">{t('Public profile')}</h1>

      {profile && (
        <div className="bg-white rounded-2xl border border-border p-4 text-sm text-foreground/70">
          <p className="font-medium text-foreground">{profile.firstname} {profile.lastname}</p>
        </div>
      )}

      <div className="bg-white rounded-2xl border border-border p-5 space-y-4">
        {profile && (
          <div>
            <p className="block text-sm font-medium text-foreground mb-2">{t('Profile photo')}</p>
            {profile.photo_removed_at && !profile.photo_url && (
              <div className="mb-3 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900" role="status">
                {t("A moderator removed your photo. Please choose a picture that follows the event's code of conduct.")}
              </div>
            )}
            <div className="flex items-center gap-4">
              <div className="relative flex-shrink-0">
                <Avatar
                  photoUrl={profile.photo_url}
                  firstname={profile.firstname}
                  lastname={profile.lastname}
                  size="xl"
                  alt={t('Profile photo of {{name}}', { name: profile.firstname + ' ' + profile.lastname })}
                />
                {photoBusy && (
                  <div className="absolute inset-0 flex items-center justify-center rounded-full bg-white/70">
                    <div className="spinner-border spinner-border-sm" role="status">
                      <span className="sr-only">{t('Loading...')}</span>
                    </div>
                  </div>
                )}
              </div>
              <div className="space-y-2">
                <div className="flex items-center gap-3">
                  <button
                    type="button"
                    className="px-4 py-2 rounded-lg border border-border text-sm font-medium text-foreground hover:bg-gray-50 disabled:opacity-50"
                    onClick={function() { fileInputRef.current && fileInputRef.current.click(); }}
                    disabled={photoBusy}
                  >
                    {profile.photo_url ? t('Change photo') : t('Upload photo')}
                  </button>
                  {profile.photo_url && (
                    <button
                      type="button"
                      className="text-sm text-red-600 hover:underline disabled:opacity-50"
                      onClick={handlePhotoRemove}
                      disabled={photoBusy}
                    >
                      {t('Remove')}
                    </button>
                  )}
                </div>
                <p className="text-xs text-foreground/60">{t("Square photos work best. We'll resize large images for you.")}</p>
              </div>
            </div>
            <input
              ref={fileInputRef}
              type="file"
              className="hidden"
              accept="image/jpeg,image/png,image/webp,image/heic"
              aria-label={t('Upload profile photo')}
              onChange={handlePhotoPick}
            />
            {photoError && <p className="mt-2 text-sm text-red-600" role="alert">{photoError}</p>}
          </div>
        )}

        <div>
          <label className="block text-sm font-medium text-foreground mb-1">{t('Headline')}</label>
          <input
            className="w-full border border-border rounded-lg px-3 py-2 text-sm"
            maxLength={160}
            value={headline}
            onChange={function(e) { setHeadline(e.target.value); }}
          />
        </div>

        <div>
          <label className="block text-sm font-medium text-foreground mb-1">{t('About me')}</label>
          <textarea
            className="w-full border border-border rounded-lg px-3 py-2 text-sm"
            rows={4}
            maxLength={2000}
            value={about}
            onChange={function(e) { setAbout(e.target.value); }}
          />
        </div>

        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="block text-sm font-medium text-foreground mb-1">{t('Pronouns')}</label>
            <input
              className="w-full border border-border rounded-lg px-3 py-2 text-sm"
              maxLength={40}
              value={pronouns}
              onChange={function(e) { setPronouns(e.target.value); }}
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-foreground mb-1">{t('Name pronunciation')}</label>
            <input
              className="w-full border border-border rounded-lg px-3 py-2 text-sm"
              maxLength={120}
              value={namePronunciation}
              onChange={function(e) { setNamePronunciation(e.target.value); }}
            />
          </div>
        </div>

        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="block text-sm font-medium text-foreground mb-1">{t('City')}</label>
            <input
              className="w-full border border-border rounded-lg px-3 py-2 text-sm"
              maxLength={120}
              value={city}
              onChange={function(e) { setCity(e.target.value); }}
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-foreground mb-1">{t('Country')}</label>
            <input
              className="w-full border border-border rounded-lg px-3 py-2 text-sm"
              maxLength={120}
              value={country}
              onChange={function(e) { setCountry(e.target.value); }}
            />
          </div>
        </div>

        <div>
          <label className="block text-sm font-medium text-foreground mb-1">{t('Affiliation')}</label>
          <input
            className="w-full border border-border rounded-lg px-3 py-2 text-sm"
            maxLength={255}
            value={affiliation}
            onChange={function(e) { setAffiliation(e.target.value); }}
          />
        </div>

        <div>
          <label className="block text-sm font-medium text-foreground mb-1">{t('Interests')}</label>
          <CreatableSelect
            isMulti
            options={availableInterests}
            value={selectedInterests}
            onChange={function(opts) { setSelectedInterests(opts || []); }}
            onCreateOption={handleInterestCreate}
            placeholder={t('Add interest')}
            classNamePrefix="react-select"
          />
        </div>

        <div className="space-y-3">
          <div>
            <label className="block text-sm font-medium text-foreground mb-1">{t('LinkedIn')}</label>
            <div className="flex items-center border border-border rounded-lg overflow-hidden text-sm">
              <span className="bg-gray-50 px-3 py-2 text-foreground/50 border-r border-border whitespace-nowrap select-none">
                linkedin.com/in/
              </span>
              <input
                className="flex-1 px-3 py-2 outline-none"
                placeholder="your-handle"
                value={links.linkedin}
                onChange={function(e) { handleLinkChange('linkedin', e.target.value); }}
              />
            </div>
          </div>
          <div>
            <label className="block text-sm font-medium text-foreground mb-1">{t('Twitter/X')}</label>
            <div className="flex items-center border border-border rounded-lg overflow-hidden text-sm">
              <span className="bg-gray-50 px-3 py-2 text-foreground/50 border-r border-border whitespace-nowrap select-none">
                x.com/
              </span>
              <input
                className="flex-1 px-3 py-2 outline-none"
                placeholder="yourhandle"
                value={links.twitter}
                onChange={function(e) { handleLinkChange('twitter', e.target.value); }}
              />
            </div>
          </div>
          <div>
            <label className="block text-sm font-medium text-foreground mb-1">{t('Google Scholar')}</label>
            <div className="flex items-center border border-border rounded-lg overflow-hidden text-sm">
              <span className="bg-gray-50 px-3 py-2 text-foreground/50 border-r border-border whitespace-nowrap select-none">
                scholar.google.com/citations?user=
              </span>
              <input
                className="flex-1 px-3 py-2 outline-none"
                placeholder="user-id"
                value={links.scholar}
                onChange={function(e) { handleLinkChange('scholar', e.target.value); }}
              />
            </div>
          </div>
          <div>
            <label className="block text-sm font-medium text-foreground mb-1">{t('Website')}</label>
            <input
              className="w-full border border-border rounded-lg px-3 py-2 text-sm"
              placeholder="https://..."
              value={links.website}
              onChange={function(e) { handleLinkChange('website', e.target.value); }}
            />
          </div>
        </div>

        <fieldset className="space-y-2">
          <legend className="block text-sm font-medium text-foreground mb-1">{t('Who can see my profile')}</legend>
          <label className="flex items-center gap-2 text-sm text-foreground">
            <input
              type="radio"
              name="profile-visibility"
              checked={visibility === 'hidden'}
              onChange={function() { setVisibility('hidden'); }}
            />
            {t('Hidden')}
          </label>
          <label className="flex items-center gap-2 text-sm text-foreground">
            <input
              type="radio"
              name="profile-visibility"
              checked={visibility === 'community'}
              onChange={function() { setVisibility('community'); }}
            />
            {t('Other attendees')}
          </label>
          {profile && profile.can_be_public && (
            <label className="flex items-start gap-2 text-sm text-foreground">
              <input
                type="radio"
                name="profile-visibility"
                className="mt-1"
                checked={visibility === 'public'}
                onChange={function() { setVisibility('public'); }}
                aria-describedby="profile-visibility-public-hint"
              />
              <span>
                {t('Other attendees and the public organisers list')}
                <span id="profile-visibility-public-hint" className="block text-foreground/60">
                  {t('Your photo, pronouns, affiliation, country and LinkedIn are added to the public list of organisers.')}
                </span>
              </span>
            </label>
          )}
        </fieldset>
      </div>

      {error && <div className="alert alert-danger">{error}</div>}
      {saveSuccess && <div className="alert alert-success">{t('Profile saved')}</div>}

      <button
        className="w-full px-5 py-3 rounded-xl bg-primary text-primary-foreground font-semibold text-sm hover:bg-primary-container transition-all"
        onClick={handleSave}
        disabled={isSaving}
      >
        {isSaving ? t('Saving...') : t('Save profile')}
      </button>
    </div>
  );
}

export default MyProfile;
