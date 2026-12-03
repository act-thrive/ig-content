import { assert, assertEquals } from "jsr:@std/assert@1";
import { type MuseRow, museMessages } from "./muse.ts";

const BASE = "https://raw.githubusercontent.com/act-thrive/ig-content/main";

function rows(n: number): MuseRow[] {
  const out: MuseRow[] = [];
  for (let i = 1; i <= n; i++) {
    out.push({
      no: i,
      post_id: `2026121${i}-am`,
      post_at: i === 3 ? "2026-12-11T12:25:00+09:00" : "2026-12-10T07:55:00+09:00",
      pose: "surprise",
      hook_text: i === 3 ? "表はこの一言で一発" : "テスト",
      prompt_ja: "くまがびっくりする",
      prompt_en: "A bear gets surprised",
    });
  }
  return out;
}

Deno.test("14行は 案内1件＋画像と文字28件＝29件を 5件ずつのかたまりにする", () => {
  const chunks = museMessages(rows(14), BASE);
  assertEquals(chunks.map((c) => c.length), [5, 5, 5, 5, 5, 4]);
  const all = chunks.flat();
  assertEquals(all[0].type, "text");
  assert((all[0] as { text: string }).text.includes("今週の Muse 動画のお願い（14本）"));
  for (let i = 0; i < 14; i++) {
    assertEquals(all[1 + i * 2].type, "image");
    assertEquals(all[2 + i * 2].type, "text");
  }
});

Deno.test("画像のURLは元画像とプレビュー用", () => {
  const img = museMessages(rows(1), BASE).flat()[1] as { originalContentUrl: string; previewImageUrl: string };
  assertEquals(img.originalContentUrl, `${BASE}/assets/characters/bear_surprise.png`);
  assertEquals(img.previewImageUrl, `${BASE}/assets/characters/line/bear_surprise.jpg`);
});

Deno.test("文字は 番号・日付（曜日）・時間帯・hook で始まり、日本語と英語の行を含む", () => {
  const t = (museMessages(rows(3), BASE).flat()[6] as { text: string }).text;
  assert(t.startsWith("③ 12/11（金）昼12:25のリール「表はこの一言で一発」"), t);
  assert(t.includes("日本語：くまがびっくりする"), t);
  assert(t.includes("English：A bear gets surprised"), t);
});

Deno.test("朝の時刻は 朝7:55 と書く（日本時間）", () => {
  const t = (museMessages(rows(1), BASE).flat()[2] as { text: string }).text;
  assert(t.startsWith("① 12/10（木）朝7:55のリール"), t);
});

// ---- Task 3：受け取りの番号の割り当て ----
import { parseNo, pickSlot, type SlotRow } from "./muse.ts";

const NOW = new Date("2026-12-10T05:00:00+09:00");
const at = (min: number) => new Date(NOW.getTime() + min * 60000).toISOString();
const slot = (id: number, no: number, min: number, status = "sent", reserved: string | null = null): SlotRow =>
  ({ id, no, post_at: at(min), status, reserved_at: reserved });

Deno.test("pickSlot：指定がなければ、まだ空いていて投稿時刻がいちばん早い行", () => {
  const r = pickSlot([slot(1, 2, 300), slot(2, 1, 200), slot(3, 3, 100, "received")], NOW);
  assertEquals(r?.id, 2);
});

Deno.test("pickSlot：10分以内に番号の指定があれば、その行", () => {
  const r = pickSlot([slot(1, 1, 200), slot(2, 5, 900, "sent", at(-9))], NOW);
  assertEquals(r?.id, 2);
});

Deno.test("pickSlot：指定から10分を過ぎていれば無視する", () => {
  const r = pickSlot([slot(1, 1, 200), slot(2, 5, 900, "sent", at(-11))], NOW);
  assertEquals(r?.id, 1);
});

Deno.test("pickSlot：投稿まで40分未満の行は選ばない", () => {
  assertEquals(pickSlot([slot(1, 1, 39)], NOW), null);
  assertEquals(pickSlot([slot(1, 1, 39), slot(2, 2, 41)], NOW)?.id, 2);
});

Deno.test("pickSlot：空いている行がなければ null", () => {
  assertEquals(pickSlot([slot(1, 1, 200, "received"), slot(2, 2, 300, "applied")], NOW), null);
  assertEquals(pickSlot([], NOW), null);
});

Deno.test("parseNo：番号だけの文字を読む", () => {
  assertEquals(parseNo("⑤"), 5);
  assertEquals(parseNo("５"), 5);
  assertEquals(parseNo("5"), 5);
  assertEquals(parseNo("5番"), 5);
  assertEquals(parseNo(" 14 "), 14);
  assertEquals(parseNo("15"), null);
  assertEquals(parseNo("0"), null);
  assertEquals(parseNo("おまかせ公開"), null);
  assertEquals(parseNo("公開 5"), null);
});
