import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';
import { routes } from './app.routes';

/** Where an address lands. No outlet, so no page is built. */
async function lands(url: string): Promise<string> {
  TestBed.configureTestingModule({ providers: [provideRouter(routes)] });
  const router = TestBed.inject(Router);
  await router.navigateByUrl(url);
  return router.url;
}

describe('the front address (trane-a123)', () => {
  it('opens the board', async () => expect(await lands('/')).toBe('/v2'));
  it('keeps the rest of the query', async () => expect(await lands('/?q=monk&view=years')).toBe('/v2?q=monk&view=years'));
  it('takes an old link with a pane stack to the legacy page', async () => expect(await lands('/?p=text:intro')).toBe('/stops?p=text:intro'));
  it('opens the board on an unknown address', async () => expect(await lands('/no/such/page')).toBe('/v2'));
  it('moves no legacy address', async () => expect(await lands('/stops/kind-of-blue')).toBe('/stops/kind-of-blue'));
  it('still redirects an old legacy address', async () => expect(await lands('/pair/so-what')).toBe('/stops?p=pair:so-what'));
});
