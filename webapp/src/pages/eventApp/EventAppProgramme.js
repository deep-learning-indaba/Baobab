import React, { Component } from 'react';
import { withTranslation } from 'react-i18next';
import { programmeService } from '../../services/eventApp/programme.service';
import { eventLocalDateKey, formatTimezoneLabel } from '../../utils/datetime';
import ProgrammeSchedule from '../../components/ProgrammeSchedule';
import { ReminderSettings, ReminderNudge } from './ReminderSettings';

function nudgeKey(eventId) {
  return 'programmeReminderNudgeDismissed:' + eventId;
}

function isNudgeDismissed(eventId) {
  try {
    return window.localStorage.getItem(nudgeKey(eventId)) === '1';
  } catch (e) {
    return false;
  }
}

function formatDayLabel(dateStr) {
  if (!dateStr) return '';
  var d = new Date(dateStr + 'T12:00:00Z');
  return d.toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' });
}

function DayButton(props) {
  return React.createElement('button', {
    onClick: props.onClick,
    className: 'px-4 py-1.5 rounded-full text-sm font-medium whitespace-nowrap flex-shrink-0 transition-colors ' +
      (props.active
        ? 'bg-primary text-white'
        : 'bg-muted text-muted-foreground hover:bg-muted/80')
  },
    React.createElement('span', { className: 'block' }, props.label),
    React.createElement('span', { className: 'block text-xs opacity-75' }, props.dateLabel)
  );
}

function FilterChip(props) {
  return React.createElement('button', {
    onClick: props.onClick,
    className: 'px-3 py-1 rounded-full text-xs font-medium whitespace-nowrap flex-shrink-0 transition-colors border ' +
      (props.active
        ? 'bg-primary/10 border-primary text-primary'
        : 'bg-white border-border text-muted-foreground hover:bg-muted/50')
  }, props.label);
}

class EventAppProgramme extends Component {
  constructor(props) {
    super(props);
    this.state = {
      sessions: [],
      sessionTypes: [],
      tracks: [],
      isLoading: true,
      error: null,
      selectedDay: null,
      selectedTypeId: null,
      selectedTrackIds: {},
      searchQuery: '',
      favouriteIds: {},
      reminderMinutes: [],
      favouritesEnabled: false,
      favouritesOnly: false,
      favouriteError: null,
      reminderError: false,
      showNudge: false,
    };
    this.handleSearch = this.handleSearch.bind(this);
    this.toggleFavourite = this.toggleFavourite.bind(this);
    this.changeReminders = this.changeReminders.bind(this);
    this.dismissNudge = this.dismissNudge.bind(this);
    this.rootRef = React.createRef();
  }

  componentDidUpdate(prevProps, prevState) {
    if (prevState.selectedDay !== this.state.selectedDay) {
      // The scrollable ancestor is the page's overflow-y-auto content pane, not
      // the window — walk up from this component's own root to find it.
      var el = this.rootRef.current;
      while (el && el !== document.body) {
        el = el.parentElement;
        if (!el) break;
        var overflowY = window.getComputedStyle(el).overflowY;
        if (overflowY === 'auto' || overflowY === 'scroll') {
          el.scrollTop = 0;
          return;
        }
      }
      window.scrollTo({ top: 0 });
    }
  }

  componentDidMount() {
    var event = this.props.event;
    if (!event) return;
    var self = this;
    Promise.all([
      programmeService.listSessions(event.id),
      programmeService.listSessionTypes(event.id),
      programmeService.listTracks(event.id),
      // Favourites are an optional layer: any failure (e.g. 403 for non-guests)
      // just leaves the programme without favourite UI.
      programmeService.listFavourites(event.id).catch(function() { return { data: null }; }),
    ]).then(function(results) {
      var sessions = results[0].data || [];
      var sessionTypes = results[1].data || [];
      var tracks = results[2].data || [];
      var favourites = results[3] && !results[3].error ? results[3].data : null;
      var favouriteIds = {};
      if (favourites && Array.isArray(favourites.session_ids)) {
        favourites.session_ids.forEach(function(id) { favouriteIds[id] = true; });
      }
      var timezone = event.timezone || 'UTC';
      // Build sorted unique days
      var daySet = {};
      sessions.forEach(function(s) {
        if (s.start_time) {
          var key = eventLocalDateKey(s.start_time, timezone);
          daySet[key] = true;
        }
      });
      var days = Object.keys(daySet).sort();
      var todayKey = eventLocalDateKey(new Date(), timezone);
      var defaultDay = days.indexOf(todayKey) !== -1 ? todayKey : (days.length > 0 ? days[0] : null);
      // Deep link: ?session=<id> selects that session's day; unknown ids are ignored.
      var linkedId = new URLSearchParams((self.props.location && self.props.location.search) || '').get('session');
      var linked = null;
      if (linkedId) {
        sessions.forEach(function(s) {
          if (String(s.id) === linkedId && s.start_time) linked = s;
        });
      }
      if (linked) defaultDay = eventLocalDateKey(linked.start_time, timezone);
      self.setState({
        favouriteIds: favouriteIds,
        reminderMinutes: (favourites && favourites.reminder_minutes) || [],
        favouritesEnabled: !!favourites,
        sessions: sessions,
        sessionTypes: sessionTypes,
        tracks: tracks,
        days: days,
        selectedDay: defaultDay,
        isLoading: false,
      }, function() {
        if (!linked || !self.rootRef.current) return;
        var card = self.rootRef.current.querySelector('[data-session-id="' + linked.id + '"]');
        if (card && card.scrollIntoView) card.scrollIntoView({ block: 'center', behavior: 'smooth' });
      });
    }).catch(function(err) {
      self.setState({ isLoading: false, error: String(err) });
    });
  }

  handleSearch(e) {
    this.setState({ searchQuery: e.target.value });
  }

  toggleFavourite(session) {
    var self = this;
    var id = session.id;
    var wasStarred = !!self.state.favouriteIds[id];
    function setStarred(starred) {
      self.setState(function(prev) {
        var next = Object.assign({}, prev.favouriteIds);
        if (starred) next[id] = true; else delete next[id];
        return { favouriteIds: next };
      });
    }
    setStarred(!wasStarred);
    self.setState({ favouriteError: null });
    var call = wasStarred ? programmeService.removeFavourite(id) : programmeService.addFavourite(id);
    call.then(function(result) {
      if (result.error) throw new Error(result.error);
      var event = self.props.event;
      if (!wasStarred && event && self.state.reminderMinutes.length > 0 && !isNudgeDismissed(event.id)) {
        self.setState({ showNudge: true });
      }
    }).catch(function() {
      setStarred(wasStarred);
      self.setState({ favouriteError: true });
    });
  }

  changeReminders(minutes) {
    var self = this;
    var event = self.props.event;
    var previous = self.state.reminderMinutes;
    self.setState({ reminderMinutes: minutes, reminderError: false });
    programmeService.setReminderMinutes(event.id, minutes).then(function(result) {
      if (result.error) throw new Error(result.error);
      self.setState({ reminderMinutes: (result.data && result.data.reminder_minutes) || [] });
    }).catch(function() {
      self.setState({ reminderMinutes: previous, reminderError: true });
    });
  }

  dismissNudge() {
    var event = this.props.event;
    try {
      window.localStorage.setItem(nudgeKey(event.id), '1');
    } catch (e) {
      // Storage unavailable: the nudge is hidden for this visit only.
    }
    this.setState({ showNudge: false });
  }

  renderStar(session) {
    var t = this.props.t;
    var starred = !!this.state.favouriteIds[session.id];
    var self = this;
    var label = starred ? t('Remove from favourites') : t('Add to favourites');
    return React.createElement('button', {
      type: 'button',
      'aria-pressed': starred,
      'aria-label': label,
      title: label,
      onClick: function(e) { e.stopPropagation(); self.toggleFavourite(session); },
      onKeyDown: function(e) { e.stopPropagation(); },
      className: 'flex items-center justify-center w-8 h-8 rounded-full hover:bg-muted/60 transition-colors'
    },
      React.createElement('i', {
        className: starred ? 'fas fa-star text-amber-500' : 'far fa-star text-muted-foreground',
        style: { fontSize: 16 }
      })
    );
  }

  getFilteredSessions() {
    var self = this;
    var state = self.state;
    var event = self.props.event;
    var timezone = (event && event.timezone) || 'UTC';
    var query = state.searchQuery.trim().toLowerCase();

    return state.sessions.filter(function(s) {
      if (state.selectedDay) {
        var dayKey = eventLocalDateKey(s.start_time, timezone);
        if (dayKey !== state.selectedDay) return false;
      }
      if (state.favouritesOnly && !state.favouriteIds[s.id]) return false;
      if (state.selectedTypeId !== null) {
        if (!s.session_type || s.session_type.id !== state.selectedTypeId) return false;
      }
      var activeTrackIds = Object.keys(state.selectedTrackIds).filter(function(k) {
        return state.selectedTrackIds[k];
      });
      if (activeTrackIds.length > 0) {
        var sessionTrackIds = (s.tracks || []).map(function(tr) { return String(tr.id); });
        var hasTrack = activeTrackIds.some(function(id) { return sessionTrackIds.indexOf(id) !== -1; });
        if (!hasTrack) return false;
      }
      if (query) {
        var titleMatch = (s.title || '').toLowerCase().indexOf(query) !== -1;
        var speakerMatch = (s.speakers || []).some(function(sp) {
          return sp.name.toLowerCase().indexOf(query) !== -1;
        });
        if (!titleMatch && !speakerMatch) return false;
      }
      return true;
    });
  }

  render() {
    var t = this.props.t;
    var event = this.props.event;
    var timezone = (event && event.timezone) || 'UTC';
    var state = this.state;
    var self = this;
    var filteredSessions = this.getFilteredSessions();

    if (state.isLoading) {
      return React.createElement('div', { className: 'w-full pt-6 text-center text-muted-foreground' },
        t('Loading')
      );
    }

    if (state.error) {
      return React.createElement('div', { className: 'w-full pt-6 text-center text-destructive' },
        state.error
      );
    }

    return React.createElement('div', { className: 'w-full', ref: this.rootRef },

      // Header + Search — opaque so the scrolling schedule never shows through
      React.createElement('div', { className: 'sticky top-0 z-20 bg-background pt-3 pb-2 border-b border-border/60 shadow-sm' },
        // Opaque band covering the scroll container's top padding (py-8), so the
        // schedule cannot peek through the gap above the sticky header.
        React.createElement('div', { 'aria-hidden': true, className: 'absolute inset-x-0 -top-8 h-8 bg-background pointer-events-none' }),
        React.createElement('div', { className: 'space-y-2' },
        React.createElement('div', { className: 'flex items-center justify-between gap-4' },
          React.createElement('h1', { className: 'font-heading text-xl font-bold text-foreground' },
            t('Programme')
          ),
          state.favouritesEnabled && React.createElement(ReminderSettings, {
            minutes: state.reminderMinutes,
            onChange: self.changeReminders,
            error: state.reminderError
          })
        ),

        state.favouritesEnabled && state.showNudge && React.createElement(ReminderNudge, {
          onDismiss: self.dismissNudge
        }),

        // Timezone notice
        React.createElement('p', { className: 'text-xs text-muted-foreground' },
          t('Times shown in') + ' ' + formatTimezoneLabel(timezone, event && event.start_date)
        ),

        state.favouriteError && React.createElement('p', { role: 'alert', className: 'text-xs text-destructive' },
          t('Could not update your favourites. Please try again.')
        ),

        // Search
        React.createElement('div', { className: 'relative' },
          React.createElement('i', { className: 'fas fa-search absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground', style: { fontSize: 14 } }),
          React.createElement('input', {
            type: 'text',
            placeholder: t('Search sessions or speakers...'),
            value: state.searchQuery,
            onChange: self.handleSearch,
            className: 'w-full pl-9 pr-4 py-1.5 text-sm border border-border rounded-lg bg-white focus:outline-none focus:ring-2 focus:ring-primary/30'
          })
        ),

        // Day chips
        state.days && state.days.length > 0 && React.createElement('div', {
          className: 'flex gap-2 overflow-x-auto pb-1 hide-scrollbar'
        },
          state.days.map(function(day, i) {
            return React.createElement(DayButton, {
              key: day,
              label: t('Day') + ' ' + (i + 1),
              dateLabel: formatDayLabel(day),
              active: state.selectedDay === day,
              onClick: function() { self.setState({ selectedDay: day }); }
            });
          })
        ),

        // Session type filter (the favourites chip leads this row, or has its own row)
        (state.sessionTypes.length > 0 || state.favouritesEnabled) && React.createElement('div', {
          className: 'flex gap-2 overflow-x-auto pb-1 hide-scrollbar'
        },
          state.favouritesEnabled && React.createElement(FilterChip, {
            label: React.createElement(React.Fragment, null,
              React.createElement('i', { className: 'fas fa-star mr-1', 'aria-hidden': true }),
              t('My favourites')
            ),
            active: state.favouritesOnly,
            onClick: function() { self.setState({ favouritesOnly: !state.favouritesOnly }); }
          }),
          state.sessionTypes.length > 0 && React.createElement(FilterChip, {
            label: t('All Types'),
            active: state.selectedTypeId === null,
            onClick: function() { self.setState({ selectedTypeId: null }); }
          }),
          state.sessionTypes.map(function(st) {
            return React.createElement(FilterChip, {
              key: st.id,
              label: st.name,
              active: state.selectedTypeId === st.id,
              onClick: function() {
                self.setState({ selectedTypeId: state.selectedTypeId === st.id ? null : st.id });
              }
            });
          })
        ),

        // Track filter
        state.tracks.length > 0 && React.createElement('div', {
          className: 'flex gap-2 overflow-x-auto pb-1 hide-scrollbar'
        },
          state.tracks.map(function(tr) {
            return React.createElement(FilterChip, {
              key: tr.id,
              label: tr.name,
              active: !!(state.selectedTrackIds[tr.id]),
              onClick: function() {
                var next = Object.assign({}, state.selectedTrackIds);
                next[tr.id] = !next[tr.id];
                self.setState({ selectedTrackIds: next });
              }
            });
          })
        )
        )
      ),

      // Schedule — grouped by start time, parallel sessions scroll horizontally
      React.createElement('div', { className: 'pt-3' },
        filteredSessions.length === 0
          ? React.createElement('p', { className: 'text-center text-muted-foreground py-12' },
              state.favouritesOnly
                ? t('You have not starred any sessions for this day yet.')
                : t('No sessions found.')
            )
          : React.createElement(ProgrammeSchedule, {
              sessions: filteredSessions,
              timezone: timezone,
              t: t,
              eventKey: event && event.key,
              linkSpeakers: true,
              renderActions: state.favouritesEnabled ? function(session) { return self.renderStar(session); } : undefined
            })
      )
    );
  }
}

export default withTranslation()(EventAppProgramme);
