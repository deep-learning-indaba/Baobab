import React, { Component } from "react";
import { Chart } from "react-google-charts";
import { eventStatsService } from "../../../services/eventStats";
import { withRouter } from "react-router";
import { withTranslation } from 'react-i18next';

class EventStatsComponent extends Component {
  constructor(props) {
    super(props);

    this.state = {
      loading: true,
      buttonLoading: false,
      stats: null,
      error: "",
    };
  }

  componentDidMount() {
    eventStatsService.getStats(
      this.props.event ?
        this.props.event.id : 0).then(result => {
          this.setState({
            loading: false,
            buttonLoading: false,
            stats: result.stats,
            error: result.error
          });
        });
  }

  getStatus = (isOpen, isOpening) => {
    if (isOpen) {
      return <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold bg-green-100 text-green-800 tracking-wide">{this.props.t("Open")}</span>
    }
    if (isOpening) {
      return <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold bg-surface-high text-muted-foreground tracking-wide">{this.props.t("Not Open")}</span>
    }
    return <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold bg-amber-100 text-amber-800 tracking-wide">{this.props.t("Closed")}</span>
  }

  // New-system events report each stage's state from its form; legacy events
  // use the event's open/close dates.
  stageStatus = (stage) => {
    const { stats } = this.state;
    const fromForms = stats && stats.form_statuses && stats.form_statuses[stage];
    if (fromForms) return { isOpen: fromForms.is_open, isOpening: fromForms.is_opening };
    const event = this.props.event;
    return { isOpen: event[`is_${stage}_open`], isOpening: event[`is_${stage}_opening`] };
  }

  pct = (num, denom) => (denom > 0 ? Math.round((num / denom) * 100) : 0);

  plotTimeSeries = (name, timeseries) => {
    if (!timeseries || timeseries.length === 0) {
      return <div></div>
    }

    return <div className="mt-4 w-full h-[100px] overflow-hidden -mx-2">
      <Chart
        chartType="ColumnChart"
        width="100%"
        height="100px"
        data={[["Date", name], ...timeseries]}
        options={
          {
            legend: { position: "none" },
            colors: [getComputedStyle(document.documentElement).getPropertyValue('--color-primary').trim() || '#0f5238'],
            backgroundColor: 'transparent',
            chartArea: { left: 0, top: 0, width: '100%', height: '100%' },
            hAxis: { textPosition: 'none', gridlines: { color: 'transparent' }, baselineColor: 'transparent' },
            vAxis: { textPosition: 'none', gridlines: { color: 'transparent' }, baselineColor: 'transparent' }
          }
        }
        loader={
          <div className="flex justify-center items-center h-full text-primary">
            <div className="animate-spin rounded-full h-5 w-5 border-b-2 border-primary"></div>
          </div>}
      />
    </div>
  }

  render() {
    const { loading, stats, error } = this.state;
    const t = this.props.t;

    if (loading) {
      return (
        <div className="flex justify-center items-center py-12">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary"></div>
        </div>
      )
    }

    if (error || !stats) {
      return <div className="bg-error/10 text-error border border-error/20 p-4 rounded-xl text-sm mb-6 mt-4">
        {error || t('Unable to load event statistics')}
      </div>
    }

    return (
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-6">
        
        {/* Applications Stats */}
        <div className="flex flex-col gap-3">
          <div className="flex items-center gap-2 px-1">
            <h3 className="font-semibold text-foreground text-sm tracking-wider">{t("Applications")}</h3>
            {this.getStatus(this.stageStatus('application').isOpen, this.stageStatus('application').isOpening)}
          </div>
          <div className={"bg-white rounded-2xl shadow-sm border border-border p-6 flex flex-col items-center text-center transition-opacity flex-1" + (this.stageStatus('application').isOpening ? " opacity-60" : "")}>
            <div className="text-4xl font-heading font-bold text-primary mb-1">{stats.num_submitted_responses}</div>
            <div className="text-sm font-semibold text-muted-foreground tracking-wider mb-6">{t("Submitted")}</div>
            
            <div className="flex w-full justify-between gap-4 border-t border-border/50 pt-4">
              <div className="flex-1">
                <div className="text-xl font-bold text-foreground">{stats.num_responses - stats.num_submitted_responses - stats.num_withdrawn_responses}</div>
                <div className="text-xs font-semibold text-muted-foreground tracking-wider mt-1">{t("Un-submitted")}</div>
              </div>
              <div className="flex-1">
                <div className="text-xl font-bold text-foreground">{stats.num_withdrawn_responses}</div>
                <div className="text-xs font-semibold text-muted-foreground tracking-wider mt-1">{t("Withdrawn")}</div>
              </div>
            </div>
            {this.plotTimeSeries(t("Submitted"), stats.submitted_timeseries)}
          </div>
        </div>

        {/* Reviews Stats */}
        <div className="flex flex-col gap-3">
          <div className="flex items-center gap-2 px-1">
            <h3 className="font-semibold text-foreground text-sm tracking-wider">{t("Reviews")}</h3>
            {this.getStatus(this.stageStatus('review').isOpen, this.stageStatus('review').isOpening)}
          </div>
          <div className={"bg-white rounded-2xl shadow-sm border border-border p-6 flex flex-col items-center text-center transition-opacity flex-1" + (this.stageStatus('review').isOpening ? " opacity-60" : "")}>
            <div className="text-4xl font-heading font-bold text-primary mb-1">{stats.reviews_completed}</div>
            <div className="text-sm font-semibold text-muted-foreground tracking-wider mb-6">{t("Completed")}</div>
            
            <div className="flex w-full justify-between gap-4 border-t border-border/50 pt-4">
              <div className="flex-1">
                <div className="text-xl font-bold text-foreground">{stats.review_incomplete}</div>
                <div className="text-xs font-semibold text-muted-foreground tracking-wider mt-1">{t("Incomplete")}</div>
              </div>
              <div className="flex-1">
                <div className="text-xl font-bold text-foreground">{stats.reviews_unallocated}</div>
                <div className="text-xs font-semibold text-muted-foreground tracking-wider mt-1">{t("Not Allocated")}</div>
              </div>
            </div>
            {this.plotTimeSeries(t("Completed"), stats.reviews_complete_timeseries)}
          </div>
        </div>

        {/* Offers Stats */}
        <div className="flex flex-col gap-3">
          <div className="flex items-center gap-2 px-1">
            <h3 className="font-semibold text-foreground text-sm tracking-wider">{t("Offers")}</h3>
            {this.getStatus(this.props.event.is_offer_open, this.props.event.is_offer_opening)}
          </div>
          <div className={"bg-white rounded-2xl shadow-sm border border-border p-6 flex flex-col items-center text-center transition-opacity flex-1" + (this.props.event.is_offer_opening ? " opacity-60" : "")}>
            <div className="text-4xl font-heading font-bold text-primary mb-1">{stats.offers_allocated}</div>
            <div className="text-sm font-semibold text-muted-foreground tracking-wider mb-6">{t("Allocated")}</div>
            
            <div className="flex w-full justify-between gap-1 border-t border-border/50 pt-4">
              <div className="flex-1">
                <div className="text-lg font-bold text-green-600">{stats.offers_accepted}</div>
                <div className="text-xs font-semibold text-muted-foreground tracking-normal mt-1">{t("Accepted")}</div>
              </div>
              <div className="flex-1">
                <div className="text-lg font-bold text-action">{stats.offers_confirmed}</div>
                <div className="text-xs font-semibold text-muted-foreground tracking-normal mt-1">{t("Confirmed")}</div>
              </div>
              <div className="flex-1">
                <div className="text-lg font-bold text-error">{stats.offers_rejected}</div>
                <div className="text-xs font-semibold text-muted-foreground tracking-normal mt-1">{t("Rejected")}</div>
              </div>
            </div>
            {this.plotTimeSeries(t("Accepted"), stats.offers_accepted_timeseries)}
          </div>
        </div>

        {/* Registration Stats */}
        <div className="flex flex-col gap-3">
          <div className="flex items-center gap-2 px-1">
            <h3 className="font-semibold text-foreground text-sm tracking-wider">{t("Registration")}</h3>
            {this.getStatus(this.stageStatus('registration').isOpen, this.stageStatus('registration').isOpening)}
          </div>
          <div className={"bg-white rounded-2xl shadow-sm border border-border p-6 flex flex-col items-center text-center transition-opacity flex-1" + (this.stageStatus('registration').isOpening ? " opacity-60" : "")}>
            <div className="text-4xl font-heading font-bold text-primary mb-1">{stats.num_registrations}</div>
            <div className="text-sm font-semibold text-muted-foreground tracking-wider mb-6">{t("Registrations")}</div>
            
            <div className="flex w-full justify-between gap-4 border-t border-border/50 pt-4 mt-auto">
              <div className="flex-1">
                <div className="text-xl font-bold text-foreground">{stats.num_guests}</div>
                <div className="text-xs font-semibold text-muted-foreground tracking-wider mt-1">{t("Total Guests")}</div>
              </div>
              <div className="flex-1">
                <div className="text-xl font-bold text-foreground">{stats.num_registered_guests}</div>
                <div className="text-xs font-semibold text-muted-foreground tracking-wider mt-1">{t("Registered Guests")}</div>
              </div>
            </div>
          </div>
        </div>

        {/* App Usage Stats */}
        <div className="flex flex-col gap-3">
          <div className="flex items-center gap-2 px-1">
            <h3 className="font-semibold text-foreground text-sm tracking-wider">{t("App Usage")}</h3>
          </div>
          <div className="bg-white rounded-2xl shadow-sm border border-border p-6 flex flex-col items-center text-center flex-1">
            <div className="text-4xl font-heading font-bold text-primary mb-1">{stats.num_app_installs}</div>
            <div className="text-sm font-semibold text-muted-foreground tracking-wider mb-6">{t("App Installs")}</div>

            <div className="flex w-full justify-between gap-4 border-t border-border/50 pt-4 mt-auto">
              <div className="flex-1">
                <div className="text-xl font-bold text-foreground">{stats.num_notifications_enabled_people}</div>
                <div className="text-xs font-semibold text-muted-foreground tracking-wider mt-1">{t("Notified (Pool)")}</div>
              </div>
              <div className="flex-1">
                <div className="text-xl font-bold text-foreground">{stats.num_notifications_enabled_attendees}</div>
                <div className="text-xs font-semibold text-muted-foreground tracking-wider mt-1">{t("Notified (Attendees)")}</div>
              </div>
            </div>
          </div>
        </div>

        {/* Attendance Stats */}
        <div className="flex flex-col gap-3">
          <div className="flex items-center gap-2 px-1">
            <h3 className="font-semibold text-foreground text-sm tracking-wider">{t("Attendance")}</h3>
          </div>
          <div className="bg-white rounded-2xl shadow-sm border border-border p-6 flex flex-col items-center text-center flex-1">
            <div className="text-4xl font-heading font-bold text-primary mb-1">{stats.num_checked_in}</div>
            <div className="text-sm font-semibold text-muted-foreground tracking-wider mb-6">
              {t("Checked In")} ({this.pct(stats.num_checked_in, stats.attendee_pool_size)}%)
            </div>

            <div className="flex w-full justify-between gap-4 border-t border-border/50 pt-4 mt-auto">
              <div className="flex-1">
                <div className="text-xl font-bold text-foreground">{stats.num_indemnity_signed}</div>
                <div className="text-xs font-semibold text-muted-foreground tracking-wider mt-1">{t("Indemnity Signed")}</div>
              </div>
              <div className="flex-1">
                <div className="text-xl font-bold text-foreground">{stats.attendee_pool_size}</div>
                <div className="text-xs font-semibold text-muted-foreground tracking-wider mt-1">{t("Attendee Pool")}</div>
              </div>
            </div>
            {stats.checkin_by_day && this.plotTimeSeries(
              t("Checked In"),
              stats.checkin_by_day.map(d => [d.day, d.count])
            )}
          </div>
        </div>

        {/* Discussion Stats */}
        <div className="flex flex-col gap-3">
          <div className="flex items-center gap-2 px-1">
            <h3 className="font-semibold text-foreground text-sm tracking-wider">{t("Discussion")}</h3>
          </div>
          <div className="bg-white rounded-2xl shadow-sm border border-border p-6 flex flex-col items-center text-center flex-1">
            <div className="text-4xl font-heading font-bold text-primary mb-1">{stats.discussion_threads}</div>
            <div className="text-sm font-semibold text-muted-foreground tracking-wider mb-6">{t("Threads")}</div>

            <div className="flex w-full justify-between gap-4 border-t border-border/50 pt-4 mt-auto">
              <div className="flex-1">
                <div className="text-xl font-bold text-foreground">{stats.discussion_replies}</div>
                <div className="text-xs font-semibold text-muted-foreground tracking-wider mt-1">{t("Replies")}</div>
              </div>
              <div className="flex-1">
                <div className="text-xl font-bold text-foreground">{stats.discussion_participants}</div>
                <div className="text-xs font-semibold text-muted-foreground tracking-wider mt-1">{t("Participants")}</div>
              </div>
            </div>
          </div>
        </div>

        {/* Announcement Stats */}
        <div className="flex flex-col gap-3">
          <div className="flex items-center gap-2 px-1">
            <h3 className="font-semibold text-foreground text-sm tracking-wider">{t("Announcements")}</h3>
          </div>
          <div className="bg-white rounded-2xl shadow-sm border border-border p-6 flex flex-col items-center text-center flex-1">
            <div className="text-4xl font-heading font-bold text-primary mb-1">{stats.announcements_sent}</div>
            <div className="text-sm font-semibold text-muted-foreground tracking-wider mb-6">{t("Sent")}</div>

            <div className="flex w-full justify-between gap-4 border-t border-border/50 pt-4 mt-auto">
              <div className="flex-1">
                <div className="text-xl font-bold text-foreground">{stats.announcements_delivered}</div>
                <div className="text-xs font-semibold text-muted-foreground tracking-wider mt-1">{t("Delivered")}</div>
              </div>
              <div className="flex-1">
                <div className="text-xl font-bold text-foreground">{stats.announcements_opened}</div>
                <div className="text-xs font-semibold text-muted-foreground tracking-wider mt-1">{t("Opened")}</div>
              </div>
            </div>
          </div>
        </div>

      </div>
    )
  }
}

export default withRouter(withTranslation()(EventStatsComponent));