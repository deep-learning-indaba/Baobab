import React, { Component } from "react";
import { withRouter } from "react-router";
import { withTranslation } from "react-i18next";
import "react-table/react-table.css";
import ReactTable from 'react-table';
import FormTextBox from "../../../components/form/FormTextBox";
import Loading from "../../../components/Loading";
import { Button } from "../../../components/ui/button";
import { registrationAdminService } from "../../../services/registration/registration.admin.service";

class RegistrationAdminComponent extends Component {
  constructor(props) {
    super(props);
    this.state = {
      isLoading: true,
      unconfirmedList: [],
      filteredList: [],
      error: "",
      searchTerm: "",
      loading: false,
      confirming: false,
      confirmError: ""
    };
  }

  getUnconfirmed = () => {
    registrationAdminService.getUnconfirmed(this.props.event ? this.props.event.id : 0, false).then(response => {
      this.setState({
        unconfirmedList: response.data || [],
        error: response.error,
        loading: false
      }, () => this.filterList());
    })
  }

  onConfirm = registrationId => {
    this.setState({ confirming: true }, () => {
      registrationAdminService.confirm(registrationId).then(response => {
        this.setState({
          confirmed: response.data,
          confirmError: response.error,
          confirming: false
        }, () => {
          this.getUnconfirmed();
        });
      });
    });
  }

  onSearchChange = field => {
    let value = field.target.value.toLowerCase();
    this.setState({
      searchTerm: value
    }, () => this.filterList());
  }

  filterList = () => {
    let value = this.state.searchTerm;
    let filteredList = this.state.unconfirmedList.filter(
      u => u.firstname.toLowerCase().indexOf(value) > -1 || u.lastname.toLowerCase().indexOf(value) > -1 || u.email.toLowerCase().indexOf(value) > -1);
    this.setState({ filteredList: filteredList });
  }

  componentDidMount() {
    this.setState({ loading: true }, () => this.getUnconfirmed());
  }

  render() {
    const { t } = this.props;
    const {
      loading,
      error,
      confirming,
      confirmError,
      confirmed,
      searchTerm,
      unconfirmedList,
      filteredList
    } = this.state;

    if (loading) {
      return <Loading />;
    }

    const columns = [
      { id: "user", Header: t("Full name"), accessor: u => u.firstname + " " + u.lastname, minWidth: 150 },
      { id: "email", Header: t("Email"), accessor: u => u.email },
      { id: "category", Header: t("Category"), accessor: u => u.user_category },
      { id: "affiliation", Header: t("Affiliation"), accessor: u => u.affiliation },
      { id: "createdAt", Header: t("Registered"), accessor: u => u.created_at },
      {
        id: "confirm",
        Header: t("Confirm"),
        accessor: u => u.registration_id,
        Cell: props => (
          <Button size="sm" onClick={() => this.onConfirm(props.value)} disabled={confirming}>
            {t("Confirm")}
          </Button>
        ),
      }
    ];
    const hasUnconfirmed = unconfirmedList && unconfirmedList.length > 0;

    return (
      <div className="w-full max-w-5xl mx-auto pt-6 text-left">
        <div className="bg-white rounded-2xl shadow-sm border border-border p-8 space-y-6">
          <h1 className="font-heading text-2xl font-bold text-foreground">{t("Unconfirmed registrations")}</h1>

          {[error, confirmError].filter(Boolean).map(message => (
            <p key={String(message)} role="alert" className="text-sm text-error">{String(message)}</p>
          ))}
          {confirmed && !confirmError && (
            <p role="status" className="text-sm font-semibold text-success">{t("Registration confirmed.")}</p>
          )}

          {hasUnconfirmed ? (
            <>
              <FormTextBox
                id="registration-search"
                placeholder={t("Search Full-name or Email")}
                value={searchTerm}
                onChange={this.onSearchChange}
              />
              <ReactTable data={filteredList} columns={columns} minRows={0} />
            </>
          ) : !error && (
            <p className="text-sm text-muted-foreground">{t("There are no unconfirmed registrations.")}</p>
          )}
        </div>
      </div>
    );
  }
}

export default withRouter(withTranslation()(RegistrationAdminComponent));
