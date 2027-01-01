const KEY = 'baobab-arrived';

/**
 * Whether this browser session has already opened a home or event page.
 * The home page sends attendees to their upcoming event only on arrival,
 * so that the home page stays reachable afterwards.
 */
export const hasArrived = () => sessionStorage.getItem(KEY) === 'true';

export const markArrived = () => sessionStorage.setItem(KEY, 'true');

/** The next person to sign in on this tab arrives afresh. */
export const resetArrival = () => sessionStorage.removeItem(KEY);
