import { describe, expect, it } from 'vitest';
import { gardenLinkTarget } from '@/routes/gardenLinks';
import { loginPathFor, returnToFromSearch } from '@/utils/loginReturn';

/** The location the router hands over for *address*: the URL parser has already normalised it. */
function locationOf(address: string) {
  const { pathname, search, hash } = new URL(address, window.location.origin);
  return { pathname, search, hash };
}

describe('gardenLinkTarget (#3518)', () => {
  it.each([
    ['/t/mein-garten/plants/4711', '/pflanzen/plant-instances/4711'],
    ['/t/mein-garten/plants/4711?from=label#care', '/pflanzen/plant-instances/4711?from=label#care'],
    ['/t/mein-garten/plants/a%2Fb', '/pflanzen/plant-instances/a%2Fb'],
    ['/t/mein-garten/pflanzen/plant-instances/4711#timeline', '/pflanzen/plant-instances/4711#timeline'],
    ['/t/mein-garten/standorte/sites/1/plan?mode=field&bed=2', '/standorte/sites/1/plan?mode=field&bed=2'],
    ['/t/mein-garten/tanks', '/tanks'],
    ['/t/mein-garten/', '/dashboard'],
    ['/t/mein-garten', '/dashboard'],
    ['/T/mein-garten/kalender', '/kalender'],
  ])('%s -> %s', (address, target) => {
    expect(gardenLinkTarget(locationOf(address))).toBe(target);
  });

  it.each([
    '/t/a//evil.example',
    '/t/a//evil.example/plants/1',
    '/t/a/\\evil.example',
    '/t/a/%5Cevil.example',
    '/t/a/x/..//evil.example',
    '/t/a/t/b',
    '/t/a/t/b/plants/1',
    '/t/a/T/b',
    '/t/a/%74/b',
    '/t/a/t',
    '/t/a/%E0%A4%A',
  ])('follows nothing for %s', (address) => {
    expect(gardenLinkTarget(locationOf(address))).toBeNull();
  });

  it.each(['/t/a/https://evil.example', '/t/a/javascript:alert(1)'])('keeps %s a path of this origin', (address) => {
    const target = gardenLinkTarget(locationOf(address));
    expect(target).not.toBeNull();
    expect(new URL(target!, window.location.origin).origin).toBe(window.location.origin);
  });

  it('survives the sign-in: the whole address comes back, garden included (UI-NFR-014 R-009/R-010)', () => {
    const address = '/t/mein-garten/plants/4711?from=label#care';
    const login = new URL(loginPathFor(locationOf(address)), window.location.origin);

    expect(login.pathname).toBe('/login');
    expect(returnToFromSearch(login.search)).toBe(address);
  });
});
