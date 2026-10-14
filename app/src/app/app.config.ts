import { ApplicationConfig, inject, provideAppInitializer, provideBrowserGlobalErrorListeners } from '@angular/core';
import { provideRouter, withComponentInputBinding, withHashLocation, withInMemoryScrolling } from '@angular/router';
import { DataService } from './core/data.service';
import { PlayerService } from './core/player.service';
import { routes } from './app.routes';

export const appConfig: ApplicationConfig = {
  providers: [
    provideBrowserGlobalErrorListeners(),
    // Hash routes: `#/album/<id>/<track>?t=<s>` links in content and in Ask answers keep working.
    provideRouter(routes, withHashLocation(), withComponentInputBinding(), withInMemoryScrolling({ scrollPositionRestoration: 'top' })),
    // The library loads before the first route renders; the player then restores the last track, paused.
    provideAppInitializer(() => {
      const data = inject(DataService), player = inject(PlayerService);
      return data.loadLibrary().then(() => { void player.restore(); });
    }),
  ],
};
