import { bootstrapApplication } from '@angular/platform-browser';
import { appConfig } from './app/app.config';
import { App } from './app/app';

// The login (trane/login.py): a 401 from our own server means the session is gone. Go to the login page; the hash
// rides along, so the page returns here after the login.
const fetch0 = window.fetch.bind(window);
window.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
  const res = await fetch0(input, init);
  if (res.status === 401) {
    const url = new URL(input instanceof Request ? input.url : String(input), location.href);
    if (url.origin === location.origin) location.assign('/login' + location.hash);
  }
  return res;
};

bootstrapApplication(App, appConfig)
  .catch((err) => console.error(err));
