import { db } from "./db";
import { SETTING_DEFAULTS, type SettingKey } from "./constants";

export async function getSettings(): Promise<Record<SettingKey, string>> {
  const rows = await db.setting.findMany();
  const out = { ...SETTING_DEFAULTS } as Record<SettingKey, string>;
  for (const r of rows) if (r.key in out) out[r.key as SettingKey] = r.value;
  return out;
}

export async function getNumberSetting(key: SettingKey): Promise<number> {
  const row = await db.setting.findUnique({ where: { key } });
  const n = Number(row?.value ?? SETTING_DEFAULTS[key]);
  return Number.isFinite(n) ? n : Number(SETTING_DEFAULTS[key]);
}
