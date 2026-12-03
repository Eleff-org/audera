# Features

The **Audera Streamer** hosts a local web app for managing devices (incl. latency adjustment), sources, player streams, and per-player DSP pipelines.

The toolbar at the bottom of the web app opens Players, Sources, Automations and Settings. Each item is an icon; touch and hold an item, or point to it, to see its name. On a wider screen, the toolbar floats in the center, above the bottom edge.

<table>
<tr>
<td align="center" width="50%" valign="top">

<img src="../website/assets/players.webp" alt="Players screen showing grouped rooms in one synchronized stream with per-player volume" width="260">

**Players** - _Listen to **Audera** everywhere_

Setup players wherever you listen and balance player volume for seemless listening throughout every room.

</td>
<td align="center" width="50%" valign="top">

<img src="../website/assets/sources.webp" alt="Sources screen listing AirPlay 2, Spotify Connect, and PlexAmp inputs" width="260">

**Sources** - _Cast to **Audera** from the sources you already use_

`AirPlay 2` for iPhone, iPad or Mac, `Spotify Connect` for Spotify Premium subscribers, and `PlexAmp` for Plex library casting.

</td>
</tr>
<tr>
<td align="center" width="50%" valign="top">

<img src="../website/assets/player-settings.webp" alt="Player settings screen with rename, latency offset, volume reset, and device details" width="260">

**Player settings** - _Tune every room._

Rename a player and manage per-player timing to compensate for room accoustics and DAC latency.

</td>
<td align="center" width="50%" valign="top">

<img src="../website/assets/dsp.webp" alt="DSP screen with a parametric EQ, biquad bands, live response curve, and pre-amp" width="260">

**DSP** - _Per-room correction_

Configure a parametric EQ per player via presets, imported configs, or crafted biquad bands.

</td>
</tr>
<tr>
<td align="center" width="50%" valign="top">

<img src="../website/assets/automations.webp" alt="Automations page with a Schedule card that plays a Plex playlist on two players" width="260">

**Automations** - _Music at the times you choose_

Open Automations from the toolbar to add an automation. An automation plays a Plex playlist on the players you choose, on a Schedule or when you start it, with a fade in and a fade out. Audera asks for the household passcode when the Automations page opens. After that, the page asks nothing again until it reloads or you open it again. Turn on PlexAmp in Sources and set a household passcode in Settings first.

Turn on Shuffle to play the playlist in random order.

Audera starts a Schedule at its time. Tap ▶ on a Manual automation to start it. Audera moves the players to PlexAmp, also from another stream, and mutes the other players on PlexAmp. PlexAmp's volume rises over the fade in and falls over the fade out. At the end, Audera pauses PlexAmp and moves each player back to its stream. To stop an automation early, turn it off.

While an automation plays, its players are in use. The other players on PlexAmp are in use too, also a player that was muted before the start. Audera keeps them muted until the end. Audera shows the chip "Wake up until 7:30 AM" in the automation's color on the Players tab, and disables the other controls of those players. To change the players in use, tap the chip and enter the household passcode. Audera then enables every player in use on the page until the page reloads, and changes no player. A move, the on/off switch or Mute on a player in use takes the player out of the automation, and Audera leaves the player where you put it at the end. A change to the volume, the latency, the name or the DSP keeps the player in the automation. The same passcode also lets the Sources tab turn off PlexAmp. Restore on the Settings tab does not change the players in use. Audera unmutes a chosen player that is muted, and mutes it again at the end.

Audera plays one automation at a time. While an automation plays, its card shows "Plays until 7:30 AM". If you tap ▶ on another automation, Audera shows "Wake up plays until 7:30 AM. Start Wind down after Wake up ends." A Schedule that comes due while another automation plays does not play that day.

</td>
<td width="50%"></td>
</tr>
</table>

## Install on your phone

Add the web app to your phone's home screen, so that Audera opens full screen with no address bar, like an app.

1. Open `audera.local` in the phone's browser.
2. On an iPhone, tap **Share**, then **Add to Home Screen**. On Android, tap **⋮**, then **Add to Home screen**.
3. Tap the **Audera** icon on the home screen.

Audera shows "Audera" on a dark screen until the web app connects to the Streamer.
