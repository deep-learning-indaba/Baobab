import React, { Component } from "react";
import { withTranslation } from "react-i18next";
import { formResponseService } from "../../../services/formResponse";
import { formServices } from "../../../services/form/form.service";
import DeleteTestResponsesDialog from "../../../components/form/DeleteTestResponsesDialog";

const STATUS_FILTERS = {
  '': { is_submitted: '', is_withdrawn: '' },
  submitted: { is_submitted: 'true', is_withdrawn: 'false' },
  draft: { is_submitted: 'false', is_withdrawn: 'false' },
  withdrawn: { is_submitted: '', is_withdrawn: 'true' }
};

class FormResponseListComponent extends Component {
  constructor(props) {
    super(props);

    this.state = {
      responses: [],
      formName: '',
      loading: true,
      error: null,
      pagination: {
        page: 1,
        per_page: 25,
        total: 0,
        pages: 0
      },
      filters: {
        is_submitted: '',
        is_withdrawn: '',
        email: '',
        name: '',
        is_test: ''
      },
      exporting: null,
      exportError: null,
      exportSheetUrl: null,
      stats: null,
      confirmDeleteTests: false,
      deletingTests: false,
      testDeleteError: null,
      deletedTestCount: null
    };
  }

  componentDidMount() {
    this.loadResponses();
    this.loadStats();
  }

  getFormId() {
    return this.props.formId || (this.props.match && this.props.match.params && this.props.match.params.formId);
  }

  loadResponses = async () => {
    this.setState({ loading: true, error: null });

    const formId = this.getFormId();
    const eventId = this.props.event ? this.props.event.id : null;

    if (!eventId) {
      this.setState({
        loading: false,
        error: this.props.t("Event information not available")
      });
      return;
    }

    const filters = {
      page: this.state.pagination.page,
      per_page: this.state.pagination.per_page,
      ...this.state.filters
    };

    const [result] = await Promise.all([
      formResponseService.getResponseListAdmin(eventId, formId, filters),
      this.loadFormName(formId)
    ]);

    if (result.error) {
      this.setState({ loading: false, error: result.error });
    } else {
      this.setState({
        responses: result.data.responses || [],
        pagination: result.data.pagination || this.state.pagination,
        loading: false
      });
    }
  };

  loadFormName = async (formId) => {
    if (this.state.formName || !formId) return;
    const result = await formServices.getFormStructure(formId, this.props.language || 'en');
    if (result.form && result.form.name) {
      const name = result.form.name;
      this.setState({
        formName: name[this.props.language] || name.en || Object.values(name)[0] || ''
      });
    }
  };

  loadStats = async () => {
    const formId = this.getFormId();
    const eventId = this.props.event ? this.props.event.id : null;
    if (!eventId || !formId) return;

    const result = await formResponseService.getResponseStats(eventId, formId);
    if (!result.error) {
      this.setState({ stats: result.stats });
    }
  };

  handlePageChange = (newPage) => {
    this.setState(
      prevState => ({
        pagination: { ...prevState.pagination, page: newPage }
      }),
      () => this.loadResponses()
    );
  };

  handleFilterChange = (filterName, value) => {
    this.setState(
      prevState => ({
        filters: { ...prevState.filters, [filterName]: value },
        pagination: { ...prevState.pagination, page: 1 }
      }),
      () => this.loadResponses()
    );
  };

  getStatusFilter() {
    const { is_submitted, is_withdrawn } = this.state.filters;
    if (is_withdrawn === 'true') return 'withdrawn';
    if (is_submitted === 'true') return 'submitted';
    if (is_submitted === 'false' && is_withdrawn === 'false') return 'draft';
    return '';
  }

  handleStatusFilterChange = (value) => {
    this.setState(
      prevState => ({
        filters: { ...prevState.filters, ...STATUS_FILTERS[value] },
        pagination: { ...prevState.pagination, page: 1 }
      }),
      () => this.loadResponses()
    );
  };

  handleDeleteTestResponses = async () => {
    const eventId = this.props.event ? this.props.event.id : null;
    const formId = this.getFormId();
    this.setState({ confirmDeleteTests: false, deletingTests: true, testDeleteError: null });
    const result = await formResponseService.deleteTestResponses(eventId, formId);
    if (result.error) {
      this.setState({ deletingTests: false, testDeleteError: result.error });
      return;
    }
    this.setState(
      prevState => ({
        deletingTests: false,
        deletedTestCount: result.deleted,
        pagination: { ...prevState.pagination, page: 1 }
      }),
      () => {
        this.loadResponses();
        this.loadStats();
      }
    );
  };

  handleSearchSubmit = (e) => {
    e.preventDefault();
    this.setState(
      prevState => ({
        pagination: { ...prevState.pagination, page: 1 }
      }),
      () => this.loadResponses()
    );
  };

  handleViewResponse = (responseId) => {
    const formId = this.getFormId();
    const eventKey = this.props.event ? this.props.event.key : null;
    this.props.history.push(`/${eventKey}/form-responses/${formId}/${responseId}`);
  };

  handleExportCsv = async () => {
    const eventId = this.props.event ? this.props.event.id : null;
    const formId = this.getFormId();
    if (!eventId || !formId || this.state.exporting) return;

    this.setState({ exporting: 'csv', exportError: null, exportSheetUrl: null });
    const result = await formResponseService.exportResponsesCsv(eventId, formId, this.state.filters);

    if (result.error) {
      this.setState({ exporting: null, exportError: result.error });
      return;
    }

    const url = window.URL.createObjectURL(result.blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = result.filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
    this.setState({ exporting: null });
  };

  handleExportSheets = async () => {
    const eventId = this.props.event ? this.props.event.id : null;
    const formId = this.getFormId();
    if (!eventId || !formId || this.state.exporting) return;

    this.setState({ exporting: 'sheets', exportError: null, exportSheetUrl: null });
    const result = await formResponseService.exportResponsesToGoogleSheets(eventId, formId, this.state.filters);

    if (result.error) {
      this.setState({ exporting: null, exportError: result.error });
      return;
    }

    this.setState({ exporting: null, exportSheetUrl: result.url });
    window.open(result.url, '_blank', 'noopener,noreferrer');
  };

  formatDuration = (seconds) => {
    const { t } = this.props;
    if (seconds === null || seconds === undefined) return '–';
    const minutes = Math.round(seconds / 60);
    if (minutes < 60) return t("~{{count}} min", { count: Math.max(minutes, 1) });
    const hours = Math.round(minutes / 60);
    if (hours < 24) return t("~{{count}} hr", { count: hours });
    const days = Math.round(hours / 24);
    return t("~{{count}} days", { count: days });
  };

  handleBack = () => {
    if (this.props.formId) {
      // Rendered from /responseList context — go back
      this.props.history.goBack();
    } else {
      const eventKey = this.props.event ? this.props.event.key : null;
      this.props.history.push(`/${eventKey}/formResponses`);
    }
  };

  render() {
    const { t } = this.props;
    const { responses, loading, error, pagination, filters, exporting, exportError, exportSheetUrl, stats, confirmDeleteTests, deletingTests, testDeleteError, deletedTestCount } = this.state;
    const testCount = stats && stats.test ? stats.test : 0;
    const deletedResponse = this.props.location && this.props.location.state && this.props.location.state.deletedResponse;

    if (loading && responses.length === 0) {
      return (
        <div className="flex justify-center items-center py-16">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary"></div>
        </div>
      );
    }

    if (error && responses.length === 0) {
      return (
        <div className="max-w-3xl mx-auto pt-8 px-4">
          <div className="bg-error/10 text-error border border-error/20 p-6 rounded-xl text-sm">
            <p className="font-semibold mb-1">{t("Error")}</p>
            <p>{error}</p>
            <button className="mt-4 text-sm font-medium text-primary hover:underline" onClick={this.handleBack}>
              ← {t("Go Back")}
            </button>
          </div>
        </div>
      );
    }

    return (
      <div className="w-full pt-6 text-left space-y-6">
        <div className="bg-white rounded-2xl shadow-sm border border-border p-8 space-y-6">
          <div className="flex items-center justify-between flex-wrap gap-3">
            <div>
              {/* An event can have several forms, so the heading names the form;
                  the generic title shows until the name has loaded. */}
              <h1 className="font-heading text-2xl font-bold text-foreground">{this.state.formName || t("Response List")}</h1>
            </div>
            <div className="flex items-center gap-2 flex-wrap">
              {testCount > 0 && (
                <button
                  onClick={() => this.setState({ confirmDeleteTests: true })}
                  disabled={deletingTests}
                  className="inline-flex items-center gap-1 px-4 py-2 rounded-lg text-sm font-semibold border border-error/40 text-error hover:bg-error/5 transition-colors disabled:opacity-40"
                >
                  <i className="fas fa-trash-alt" />
                  {deletingTests ? t("Deleting…") : t("Delete test responses")}
                </button>
              )}
              <button
                onClick={this.handleExportCsv}
                disabled={!!exporting || pagination.total === 0}
                className="inline-flex items-center gap-1 px-4 py-2 rounded-lg text-sm font-semibold border border-border text-foreground hover:bg-surface-high transition-colors disabled:opacity-40"
              >
                {exporting === 'csv' ? t("Exporting…") : t("Export CSV")}
              </button>
              <button
                onClick={this.handleExportSheets}
                disabled={!!exporting || pagination.total === 0}
                className="inline-flex items-center gap-1 px-4 py-2 rounded-lg text-sm font-semibold border border-border text-foreground hover:bg-surface-high transition-colors disabled:opacity-40"
              >
                {exporting === 'sheets' ? t("Exporting…") : t("Export to Google Sheets")}
              </button>
              {!this.props.formId && (
                <button onClick={this.handleBack}
                        className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">
                  ← {t("Back to Forms")}
                </button>
              )}
            </div>
          </div>

          {stats && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-x-6 gap-y-5 py-5 border-y border-border/60">
              <div>
                <div className="text-xs font-semibold text-muted-foreground uppercase tracking-wide">
                  {t("Total responses")}
                </div>
                <div className="mt-1 text-2xl font-bold text-foreground">{stats.total}</div>
              </div>
              <div>
                <div className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground uppercase tracking-wide">
                  <span className="w-1.5 h-1.5 rounded-full bg-green-500"></span>
                  {t("Submitted")}
                </div>
                <div className="mt-1 text-2xl font-bold text-foreground">{stats.submitted}</div>
              </div>
              <div>
                <div className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground uppercase tracking-wide">
                  <span className="w-1.5 h-1.5 rounded-full bg-amber-500"></span>
                  {t("Draft")}
                </div>
                <div className="mt-1 text-2xl font-bold text-foreground">{stats.draft}</div>
              </div>
              <div>
                <div className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground uppercase tracking-wide">
                  <span className="w-1.5 h-1.5 rounded-full bg-error"></span>
                  {t("Withdrawn")}
                </div>
                <div className="mt-1 text-2xl font-bold text-foreground">{stats.withdrawn}</div>
              </div>
              <div>
                <div className="text-xs font-semibold text-muted-foreground uppercase tracking-wide">
                  {t("Submission rate")}
                </div>
                <div className="mt-1 text-2xl font-bold text-foreground">{stats.submission_rate}%</div>
              </div>
              <div>
                <div className="text-xs font-semibold text-muted-foreground uppercase tracking-wide">
                  {t("Avg. time to submit")}
                </div>
                <div className="mt-1 text-2xl font-bold text-foreground">
                  {this.formatDuration(stats.avg_completion_seconds)}
                </div>
              </div>
              <div>
                <div className="text-xs font-semibold text-muted-foreground uppercase tracking-wide">
                  {t("Last submission")}
                </div>
                <div className="mt-1 text-2xl font-bold text-foreground">
                  {stats.last_submitted_timestamp ? new Date(stats.last_submitted_timestamp).toLocaleDateString() : '–'}
                </div>
              </div>
            </div>
          )}

          {deletedResponse && (
            <div className={`px-4 py-3 rounded-xl text-sm border ${deletedResponse.emailSent || deletedResponse.isTest
              ? 'bg-green-50 text-green-700 border-green-200'
              : 'bg-amber-50 text-amber-700 border-amber-200'}`}>
              {deletedResponse.isTest
                ? t("Test response deleted.")
                : deletedResponse.emailSent
                  ? t("Response deleted. The respondent has been emailed to let them know.")
                  : t("Response deleted, but the email to the respondent could not be sent. Please let them know yourself.")}
            </div>
          )}

          {deletedTestCount !== null && (
            <div role="status" className="px-4 py-3 rounded-xl text-sm border bg-green-50 text-green-700 border-green-200">
              {t("{{count}} test responses deleted.", { count: deletedTestCount })}
            </div>
          )}

          {testDeleteError && (
            <div className="bg-error/10 text-error border border-error/20 px-4 py-3 rounded-xl text-sm">
              {testDeleteError}
            </div>
          )}

          <DeleteTestResponsesDialog
            visible={confirmDeleteTests}
            count={testCount}
            onOK={this.handleDeleteTestResponses}
            onCancel={() => this.setState({ confirmDeleteTests: false })}
          />

          {exportError && (
            <div className="bg-error/10 text-error border border-error/20 px-4 py-3 rounded-xl text-sm">
              {exportError}
            </div>
          )}

          {exportSheetUrl && (
            <div className="bg-green-50 text-green-700 border border-green-200 px-4 py-3 rounded-xl text-sm flex items-center justify-between gap-3">
              <span>{t("Google Sheet created — it should have opened in a new tab.")}</span>
              <a href={exportSheetUrl} target="_blank" rel="noopener noreferrer"
                 className="font-medium underline whitespace-nowrap">
                {t("Open spreadsheet")}
              </a>
            </div>
          )}

          <form onSubmit={this.handleSearchSubmit} className="grid grid-cols-1 md:grid-cols-5 gap-4">
            <div className="space-y-2">
              <label className="block text-sm font-semibold text-foreground/90">{t("Filter by email")}</label>
              <input
                type="text"
                className="w-full px-3 py-2 rounded-lg border border-border text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
                placeholder={t("Search")}
                value={filters.email}
                onChange={(e) => this.setState(p => ({ filters: { ...p.filters, email: e.target.value } }))}
              />
            </div>

            <div className="space-y-2">
              <label className="block text-sm font-semibold text-foreground/90">{t("Filter by name")}</label>
              <input
                type="text"
                className="w-full px-3 py-2 rounded-lg border border-border text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
                placeholder={t("Search")}
                value={filters.name}
                onChange={(e) => this.setState(p => ({ filters: { ...p.filters, name: e.target.value } }))}
              />
            </div>

            <div className="space-y-2">
              <label className="block text-sm font-semibold text-foreground/90">{t("Status")}</label>
              <select
                className="w-full px-3 py-2 rounded-lg border border-border text-sm bg-white focus:outline-none focus:ring-2 focus:ring-primary/30"
                value={this.getStatusFilter()}
                onChange={(e) => this.handleStatusFilterChange(e.target.value)}
              >
                <option value="">{t("All")}</option>
                <option value="submitted">{t("Submitted")}</option>
                <option value="draft">{t("Draft")}</option>
                <option value="withdrawn">{t("Withdrawn")}</option>
              </select>
            </div>

            <div className="space-y-2">
              <label className="block text-sm font-semibold text-foreground/90">{t("Test responses")}</label>
              <select
                className="w-full px-3 py-2 rounded-lg border border-border text-sm bg-white focus:outline-none focus:ring-2 focus:ring-primary/30"
                value={filters.is_test}
                onChange={(e) => this.handleFilterChange('is_test', e.target.value)}
              >
                <option value="">{t("All")}</option>
                <option value="false">{t("Real only")}</option>
                <option value="true">{t("Tests only")}</option>
              </select>
            </div>

            <div className="flex items-end pb-0">
              <button type="submit"
                      className="w-full inline-flex items-center justify-center px-5 py-2.5 rounded-lg text-sm font-semibold bg-primary text-primary-foreground hover:bg-primary/90 transition-colors shadow-sm">
                {t("Search")}
              </button>
            </div>
          </form>

          {responses.length === 0 ? (
            <div className="py-12 text-center text-muted-foreground">
              <p className="text-sm">{t("No responses match your current filters.")}</p>
            </div>
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-border">
                      <th className="text-left font-bold py-2 pr-4 text-foreground/80">{t("Name")}</th>
                      <th className="text-left font-bold py-2 pr-4 text-foreground/80">{t("Email")}</th>
                      <th className="text-left font-bold py-2 pr-4 text-foreground/80">{t("Status")}</th>
                      <th className="text-left font-bold py-2 pr-4 text-foreground/80">{t("Started")}</th>
                      <th className="text-left font-bold py-2 pr-4 text-foreground/80">{t("Submitted")}</th>
                      <th className="text-left font-bold py-2 pr-4 text-foreground/80">{t("Answers")}</th>
                      <th className="py-2"></th>
                    </tr>
                  </thead>
                  <tbody>
                    {responses.map(response => (
                      <tr key={response.id}
                          className={`border-b border-border/40 hover:bg-surface-low/50 transition-colors ${response.is_withdrawn ? 'opacity-60' : ''}`}>
                        <td className="py-2 pr-4 font-medium">
                          {response.user.user_title} {response.user.firstname} {response.user.lastname}
                          {response.is_test && (
                            <span className="ml-2 inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold border bg-amber-50 text-amber-700 border-amber-200">
                              {t("Test")}
                            </span>
                          )}
                        </td>
                        <td className="py-2 pr-4 text-muted-foreground">{response.user.email}</td>
                        <td className="py-2 pr-4">
                          <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold border ${
                            response.is_withdrawn ? 'bg-error/10 text-error border-error/20' :
                            response.is_submitted ? 'bg-green-50 text-green-700 border-green-200' :
                            'bg-amber-50 text-amber-700 border-amber-200'
                          }`}>
                            {response.is_withdrawn ? t("Withdrawn") :
                             response.is_submitted ? t("Submitted") : t("Draft")}
                          </span>
                        </td>
                        <td className="py-2 pr-4 text-muted-foreground">
                          {response.started_timestamp ? new Date(response.started_timestamp).toLocaleDateString() : '-'}
                        </td>
                        <td className="py-2 pr-4 text-muted-foreground">
                          {response.submitted_timestamp ? new Date(response.submitted_timestamp).toLocaleDateString() : '-'}
                        </td>
                        <td className="py-2 pr-4 text-muted-foreground">{response.answer_count}</td>
                        <td className="py-2">
                          <button
                            onClick={() => this.handleViewResponse(response.id)}
                            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold border border-primary/30 text-primary hover:bg-primary/5 transition-colors"
                          >
                            {t("View")}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {pagination.pages > 1 && (
                <div className="flex items-center justify-between pt-4 border-t border-border/40">
                  <button
                    className="inline-flex items-center gap-1 px-4 py-2 rounded-lg text-sm font-semibold border border-border text-foreground hover:bg-surface-high transition-colors disabled:opacity-40"
                    disabled={pagination.page === 1}
                    onClick={() => this.handlePageChange(pagination.page - 1)}
                  >
                    ← {t("Previous")}
                  </button>
                  <span className="text-sm text-muted-foreground">
                    {t("Page {{current}} of {{total}}", { current: pagination.page, total: pagination.pages })}
                    {" "}({t("{{count}} total", { count: pagination.total })})
                  </span>
                  <button
                    className="inline-flex items-center gap-1 px-4 py-2 rounded-lg text-sm font-semibold border border-border text-foreground hover:bg-surface-high transition-colors disabled:opacity-40"
                    disabled={pagination.page === pagination.pages}
                    onClick={() => this.handlePageChange(pagination.page + 1)}
                  >
                    {t("Next")} →
                  </button>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    );
  }
}

export default withTranslation()(FormResponseListComponent);
