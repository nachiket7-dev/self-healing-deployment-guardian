/**
 * Recorded releases of the real guardian, saved by scripts/record_release.py: what the page showed, moment by moment.
 * They greet everyone who arrives, and mock mode is made of them. Nothing in them is written by hand.
 */
import app from "../../../apps/bookshop/app.json";
import type { Fact, Frame, Release, Reply, Room } from "./release";

type Around = Pick<Room, "app" | "releases" | "watch_windows">;

export interface Recording {
  /** What the page showed around the release, before it and after it. */
  room: Around;
  after: Around;
  release: Pick<Release, "version" | "title" | "from_version" | "started_at" | "windows" | "facts" | "without" | "after" | "decided" | "blamed">;
  frames: Frame[];
  answers: [Reply, Reply][];
}

const files = import.meta.glob<{ default: Recording }>("./recordings/*.json");
const path = (name: string) => `./recordings/${name}.json`;
/** Named after the version they began with and the one they released, like 1.0-1.2. */
export const isRecorded = (name: string) => path(name) in files;

/** Every version there can be. 1.2a is 1.2 without the first change that app.json lists for it, as in catalog.py. */
const VERSIONS = app.releases.flatMap(({ version, title, changes }) => [
  { value: version, label: `${version}, ${title.toLowerCase()}` },
  ...Object.keys(changes).map((file, i) => ({ value: version + "abc"[i], label: `${version + "abc"[i]}, ${version} without the change in ${file}` })),
]);
/** What a visitor can choose from on arriving: the recorded releases that began with the first version of the shop. */
export const RECORDED = VERSIONS.filter((v) => isRecorded(`${app.serving}-${v.value}`));
/** The one that plays by itself: a release that goes wrong, and is taken back. */
export const FIRST = "1.2";
export const loadRecorded = (version: string) => loadRecording(`${app.serving}-${version}`);

export async function loadRecording(name: string): Promise<Recording> {
  if (!isRecorded(name)) throw new Error("There is no recording of this release.");
  return (await files[path(name)]()).default;
}

export const secondsOf = (recording: Recording) => recording.frames.at(-1)!.at_s;

/** The release as it was after so many seconds. */
export function momentOf({ release, frames }: Recording, seconds: number, id = 0): Release {
  const { at_s: _, windows, decided, facts, ...frame } = frames.filter((f) => f.at_s <= seconds).at(-1) ?? frames[0];
  const soFar = { windows: release.windows.slice(0, windows), decided: release.decided?.slice(0, decided) };
  return { ...release, ...frame, id, ...soFar, facts: Object.fromEntries(facts.map((k): [string, Fact] => [k, release.facts[k]])) };
}
