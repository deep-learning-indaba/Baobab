export const isEventAdmin = (user, event) => {
    if (!user) {
      return false;
    }
    return (
      user.is_admin ||
      (user.roles &&
        user.roles.some(
          r => r.role === "admin" && event && r.event_id === event.id
        ))
    );
  };

  export const isRegistrationAdmin = (user, event) => {
    if (!user) {
      return false;
    }
    return (
      user.is_admin ||
      (user.roles &&
        user.roles.some(
          r =>
            (r.role === "admin" || r.role === "registration-admin") &&
            event &&
            r.event_id === event.id
        ))
    );
  };

  export const isRegistrationVolunteer = (user, event) => {
    if (!user) {
      return false;
    }
    return (
      user.is_admin ||
      (user.roles &&
        user.roles.some(
          r =>
            (r.role === "admin" ||
              r.role === "registration-admin" ||
              r.role === "registration-volunteer") &&
            event &&
            r.event_id === event.id
        ))
    );
  };

  export const isEventTreasurer = (user, event) => {
    if (!user) {
      return false;
    }
    return (
      user.is_admin ||
      (user.roles &&
        user.roles.some(
          r =>
            (r.role === "admin" || r.role === "treasurer") &&
            event &&
            r.event_id === event.id
        ))
    );
  };

  export const isEventReviewer = (user, event) => {
    if (!user) {
      return false;
    }
    return (
      user.roles &&
      user.roles.some(
        r => r.role === "reviewer" && event && r.event_id === event.id
      )
    );
  };

  export const isProgrammeEditor = (user, event) => {
    if (!user) {
      return false;
    }
    return (
      user.is_admin ||
      (user.roles &&
        user.roles.some(
          r =>
            (r.role === "admin" || r.role === "programme-editor") &&
            event &&
            r.event_id === event.id
        ))
    );
  };

  export const isCommsOfficer = (user, event) => {
    if (!user) {
      return false;
    }
    return (
      user.is_admin ||
      (user.roles &&
        user.roles.some(
          r =>
            (r.role === "admin" || r.role === "comms-officer") &&
            event &&
            r.event_id === event.id
        ))
    );
  };

  const eventCreatorRoles = user =>
    user && Array.isArray(user.event_group_roles)
      ? user.event_group_roles.filter(r => r.role === "event-creator")
      : [];

  export const creatableGroupIds = user =>
    eventCreatorRoles(user).map(r => r.event_group_id);

  export const canCreateEvents = user =>
    !!user && (!!user.is_admin || eventCreatorRoles(user).length > 0);

  export const isFormResponseViewer = (user, event) => {
    if (!user) {
      return false;
    }
    return (
      user.is_admin ||
      (user.roles &&
        user.roles.some(
          r =>
            (r.role === "admin" || r.role === "form-viewer") &&
            event &&
            r.event_id === event.id
        ))
    );
  };
