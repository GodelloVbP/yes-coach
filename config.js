// Filled in once from Supabase: Project Settings, API. The anon key is meant to be public;
// row-level security in schema.sql is what keeps each user's data private.
window.YC_CONFIG = {
  supabaseUrl: 'https://qazvzhhoalkyyasakphs.supabase.co',
  supabaseAnonKey: 'sb_publishable_xm8P_yz9T-96YfcI2doESw_FOhLtALt',
  appUrl: 'https://godellovbp.github.io/yes-coach/',
  turnstileKey: '0x4AAAAAAF0wHRoRqdBkO_As', // Cloudflare Turnstile site key (public); the secret lives in Supabase
  userCounterMin: 100, // the sign-in page shows how many people train here only from this number up
  vapidPublicKey: 'BENmNEVipXAXFW4j4FK_MGZZUoidxwnY9nn4NMnz9JRJMIj9-3kUdZ-qZGTUeqpaxbvrTWBa99Nc-6BG7Y7IWps', // rest alerts: the public key from `node tools/vapid.mjs` (the private one lives in Supabase). Empty keeps the feature hidden.
  strava: true, // Strava connection: needs strava.sql, the strava function and its secrets (all in place); false hides it for everyone
  // a new Strava app lets one athlete connect until Strava reviews it, so only these accounts see it. Empty list: everyone. This file is public, so an
  // account is a code made from its sign-in email in small letters: printf %s 'yes-coach:name@example.com' | shasum -a 256
  stravaOnly: ['a2598a91a9f74831f56aeb24479758c87cb2a2308fb18377afe95f2b22165654', 'e42963b658d20bdbc1d7b2afec005b0cb1513e09d0cfc877be8746cd557f3699'],
  // Each new feature has its own list of accounts that see it; an empty list is everyone. Open one by emptying its list. Never leave an address here: this file is public.
  planCheckOnly: [], // the plan check card and Fix my plan on the Plan page: open to everyone (Fix my plan has Undo)
  easyWeekOnly: [], // the easier-week card on Train: open to everyone
  effortOnly: [], // the "How did the last set feel?" tap after the last set: open to everyone
  calendarFeedOnly: [], // the calendar link on Train: open to everyone
  calendarFeed: true, // the calendar link on Train: needs calendar.sql and the calendar function (README, Calendar link); false hides it for everyone
  newMenu: 'try', // the menus of 22 December 2026 (Back works, five tabs, More as a list). 'try': everyone keeps the menus from before, a device turns the new ones on with the owner's button on top of More, or with five taps on the line under Appearance. true: new for everyone. false: old for everyone (README, Menus)
  newLook: true, // the look of 22 December 2026 (blue card for today, slanted shapes, icons, pages that slide). It needs newMenu. false: the look from before, for everyone (README, Menus)
  menuSwitch: true, // More, Appearance, Look and Menus: each device can go back to the old look or the old menus itself. false hides those choices
  contactEmail: 'stijesiebelink@gmail.com', // shown on the privacy page
};
