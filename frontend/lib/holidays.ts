// Iran's official holidays. Fixed solar ones repeat every year; the lunar-calendar ones move, so they are
// listed per Jalali year. Add each new year's list from the official calendar (only 1405 is filled in).
const FIXED: Record<string, string> = {
  "1/1": "نوروز", "1/2": "نوروز", "1/3": "نوروز", "1/4": "نوروز", "1/12": "روز جمهوری اسلامی", "1/13": "روز طبیعت",
  "3/14": "رحلت امام خمینی", "3/15": "قیام ۱۵ خرداد", "11/22": "پیروزی انقلاب", "12/29": "ملی شدن صنعت نفت",
};

const LUNAR: Record<number, Record<string, string>> = {
  1405: {
    "1/1": "نوروز و عید فطر", "1/2": "نوروز و تعطیل عید فطر", "1/25": "شهادت امام صادق (ع)",
    "3/6": "عید قربان", "3/14": "عید غدیر و رحلت امام خمینی", "4/3": "تاسوعا", "4/4": "عاشورا",
    "5/13": "اربعین", "5/21": "رحلت پیامبر (ص) و شهادت امام حسن (ع)", "5/22": "شهادت امام رضا (ع)", "5/30": "شهادت امام حسن عسکری (ع)",
    "6/8": "ولادت پیامبر (ص) و امام صادق (ع)", "8/22": "شهادت حضرت فاطمه (س)", "10/2": "ولادت امام علی (ع)", "10/16": "مبعث",
    "11/4": "نیمه‌ی شعبان", "12/9": "شهادت امام علی (ع)", "12/19": "عید فطر", "12/20": "تعطیل عید فطر",
  },
};

/** Name of the official holiday on a Jalali date (month 1-12), or undefined. Fridays are not included. */
export function holidayName(jy: number, jm: number, jd: number): string | undefined {
  const key = `${jm}/${jd}`;
  return LUNAR[jy]?.[key] ?? FIXED[key];
}
