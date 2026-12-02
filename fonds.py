from __future__ import annotations

import csv
import io
import logging
import re
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd
import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


# ============================================================
# НАЛАШТУВАННЯ
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output"
RAW_DIR = OUTPUT_DIR / "raw"

# Назви ETF тут — конкретні інструменти для аналізу індексів,
# а не рекомендація купувати саме ці share classes.
#
# Якщо сторінка перестане працювати, змініть її URL у цьому списку.
FUNDS = [
    {
        "name": "S&P 500 / IVV",
        "page_url": (
            "https://www.ishares.com/us/products/239726/"
            "ishares-sp-500-etf"
        ),
    },
    {
        "name": "Dow Jones Industrial Average / CIND",
        "page_url": (
            "https://www.ishares.com/uk/professionals/en/"
            "products/253713/"
        ),
    },
    {
        "name": "Russell 2000 / IWM",
        "page_url": (
            "https://www.ishares.com/us/products/239710/"
            "ishares-russell-2000-etf"
        ),
    },
    {
        "name": "Nikkei 225 / CNKY",
        "page_url": (
            "https://www.ishares.com/uk/individual/en/"
            "products/253742/ishares-nikkei-225-ucits-etf"
        ),
    },
    {
        "name": "MSCI Emerging Markets / EEM",
        "page_url": (
            "https://www.ishares.com/us/products/239637/"
            "ishares-msci-emerging-markets-etf"
        ),
    },
    {
        "name": "STOXX Europe 600 / EXSA",
        "page_url": (
            "https://www.ishares.com/ch/individual/en/products/"
            "251931/ishares-stoxx-europe-600-ucits-etf-de-fund"
        ),
    },
    {
        "name": "NASDAQ-100 / CNDX",
        "page_url": (
            "https://www.ishares.com/uk/professionals/en/"
            "products/253741/ishares-nasdaq-100-ucits-etf"
        ),
    },
    {
        "name": "FTSE 100 / ISF",
        "page_url": (
            "https://www.ishares.com/uk/individual/en/"
            "products/251795"
        ),
    },
    {
        "name": "DAX / iShares Core DAX",
        # За потреби замініть на актуальну англомовну
        # сторінку конкретного iShares Core DAX ETF.
        "page_url": (
            "https://www.ishares.com/uk/individual/en/products/"
            "251464/ishares-dax-ucits-etf-de-fund"
        ),
    },
    {
        "name": "MSCI World / URTH",
        "page_url": (
            "https://www.ishares.com/us/products/239696/"
            "ishares-msci-world-etf"
        ),
    },
]

SECTOR_TRANSLATIONS = {
    "Information Technology": "Технології",
    "Financials": "Фінанси",
    "Health Care": "Охорона здоров’я",
    "Industrials": "Промисловість",
    "Communication Services": "Комунікаційні послуги",
    "Consumer Discretionary": "Споживчі товари та послуги вибіркового попиту",
    "Consumer Staples": "Споживчі товари першої необхідності",
    "Energy": "Енергетика",
    "Materials": "Матеріали та сировина",
    "Utilities": "Комунальні послуги",
    "Real Estate": "Нерухомість",
    "Cash and/or Derivatives": "Готівка та деривативи",
}

OUTPUT_COLUMNS = [
    "акція",
    "фонд",
    "відсоток",
    "сектор",
    "сектор_оригінал",
    "тікер",
    "країна",
    "дата_даних",
    "джерело",
]


# ============================================================
# HTTP
# ============================================================

def create_session() -> requests.Session:
    session = requests.Session()

    retry = Retry(
        total=3,
        backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
        respect_retry_after_header=True,
    )

    adapter = HTTPAdapter(max_retries=retry)

    session.mount("https://", adapter)
    session.mount("http://", adapter)

    session.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/130.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    })

    return session


def is_html(content: bytes) -> bool:
    beginning = content[:2000].decode(
        "utf-8-sig", errors="replace"
    ).lstrip().lower()

    return (
        "<!doctype html" in beginning
        or "<html" in beginning
    )


def get_csv_candidates(
    session: requests.Session,
    page_url: str,
) -> list[str]:
    """
    Шукає посилання holdings CSV на сторінці ETF.
    Додає також можливий latest-holdings.csv як резервний варіант.
    """

    response = session.get(page_url, timeout=(15, 60))
    response.raise_for_status()

    soup = BeautifulSoup(response.content, "html.parser")
    candidates = []

    # Спочатку — явне посилання на актуальні holdings.
    for tag in soup.select('a[data-id="holdings-csv-link"]'):
        href = tag.get("href")
        if href:
            candidates.append(urljoin(response.url, href))

    # Старі та альтернативні формати посилань.
    for tag in soup.find_all("a", href=True):
        href = tag["href"]
        lower_href = href.lower()
        label = tag.get_text(" ", strip=True).lower()

        is_holdings_csv = (
            "latest-holdings.csv" in lower_href
            or (
                "filetype=csv" in lower_href
                and (
                    "holding" in lower_href
                    or "holding" in label
                )
            )
        )

        if is_holdings_csv:
            candidates.append(urljoin(response.url, href))

    # Посилання може бути в JSON-LD або іншому script-блоці.
    for script in soup.find_all("script"):
        script_text = script.string or script.get_text()

        for match in re.findall(
            r'https?://[^"\'<>\s]+latest-holdings\.csv',
            script_text,
        ):
            candidates.append(match.replace("\\/", "/"))

    # Резервний сучасний endpoint.
    canonical = soup.find("link", rel="canonical")
    base_url = response.url

    if canonical and canonical.get("href"):
        base_url = urljoin(response.url, canonical["href"])

    base_url = base_url.split("?")[0].rstrip("/")
    candidates.append(base_url + "/latest-holdings.csv")

    # Прибираємо повтори зі збереженням порядку.
    return list(dict.fromkeys(candidates))


# ============================================================
# CSV-ПАРСЕР
# ============================================================

def decode_csv(content: bytes) -> str:
    if not content:
        raise ValueError("Отримано порожню відповідь.")

    if is_html(content):
        raise ValueError("Замість CSV отримано HTML-сторінку.")

    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(
            "Не вдалося прочитати CSV як UTF-8."
        ) from exc


def find_header(text: str):
    """
    Повертає:
        lines, header_index, delimiter
    """

    required = {
        "Ticker",
        "Name",
        "Sector",
        "Asset Class",
        "Weight (%)",
    }

    lines = text.splitlines(keepends=True)

    for index, line in enumerate(lines):
        for delimiter in (",", ";", "\t"):
            try:
                fields = next(
                    csv.reader([line], delimiter=delimiter)
                )
            except csv.Error:
                continue

            fields = {field.strip() for field in fields}

            if required.issubset(fields):
                return lines, index, delimiter

    preview = "".join(lines[:12])

    raise ValueError(
        "Не знайдено англомовний заголовок holdings CSV.\n"
        f"Початок відповіді:\n{preview}"
    )


def extract_holdings_date(
    lines: list[str],
    header_index: int,
    delimiter: str,
) -> str:
    """
    Зберігає дату в тому вигляді, у якому її надав iShares.
    Якщо дати немає — залишає порожнє значення.
    """

    for line in lines[:header_index]:
        fields = next(csv.reader([line], delimiter=delimiter))

        if not fields:
            continue

        label = fields[0].strip().casefold()

        if "holdings as of" in label and len(fields) > 1:
            return fields[1].strip()

    return ""


def parse_ishares_csv(
    content: bytes,
    fund_name: str,
    source_url: str,
) -> pd.DataFrame:
    text = decode_csv(content)
    lines, header_index, delimiter = find_header(text)

    holdings_date = extract_holdings_date(
        lines,
        header_index,
        delimiter,
    )

    reader = csv.reader(
        io.StringIO("".join(lines[header_index:])),
        delimiter=delimiter,
        strict=True,
    )

    header = [value.strip() for value in next(reader)]

    if len(header) != len(set(header)):
        raise ValueError("Заголовок містить повторювані колонки.")

    rows = []
    table_ended = False

    try:
        for row in reader:
            blank = (
                not row
                or all(
                    not value.replace("\ufeff", "").strip()
                    for value in row
                )
            )

            if blank:
                if rows:
                    table_ended = True
                continue

            if table_ended:
                # Не ігноруємо другу таблицю непомітно.
                if len(row) == len(header):
                    raise ValueError(
                        "Після порожнього роздільника знайдено "
                        "рядок тієї самої ширини, що й таблиця. "
                        "Потрібна перевірка CSV."
                    )
                # Текстові примітки після holdings не є даними.
                continue

            if len(row) != len(header):
                raise ValueError(
                    f"Некоректна кількість полів біля рядка "
                    f"{header_index + 1 + reader.line_num}: "
                    f"очікувалося {len(header)}, "
                    f"отримано {len(row)}."
                )

            rows.append(row)

    except csv.Error as exc:
        raise ValueError(f"Помилка структури CSV: {exc}") from exc

    if not rows:
        raise ValueError("Таблиця holdings порожня.")

    df = pd.DataFrame(rows, columns=header)

    for column in df.columns:
        df[column] = df[column].str.strip()

    # У результат потрапляють лише акції.
    equity_mask = df["Asset Class"].str.casefold().eq("equity")
    df = df.loc[equity_mask].copy()

    if df.empty:
        raise ValueError(
            "Не знайдено акцій із класом активів Equity."
        )

    weight_text = (
        df["Weight (%)"]
        .str.replace("\u00a0", "", regex=False)
        .str.replace(" ", "", regex=False)
        .str.replace("%", "", regex=False)
        .str.replace(",", ".", regex=False)
    )

    weights = pd.to_numeric(weight_text, errors="coerce")

    if weights.isna().any():
        bad = df.loc[
            weights.isna(),
            ["Ticker", "Name", "Weight (%)"],
        ]

        raise ValueError(
            "Не вдалося перетворити ваги на числа:\n"
            + bad.to_string(index=False)
        )

    country = (
        df["Location"]
        if "Location" in df.columns
        else pd.Series("", index=df.index)
    )

    sectors = df["Sector"].map(SECTOR_TRANSLATIONS)
    sectors = sectors.fillna(df["Sector"])

    result = pd.DataFrame({
        "акція": df["Name"],
        "фонд": fund_name,
        "відсоток": weights,
        "сектор": sectors,
        "сектор_оригінал": df["Sector"],
        "тікер": df["Ticker"],
        "країна": country,
        "дата_даних": holdings_date,
        "джерело": source_url,
    })

    # Не нормалізуємо ваги й не видаляємо нульові позиції.
    return result[OUTPUT_COLUMNS].reset_index(drop=True)


def download_fund(
    session: requests.Session,
    fund: dict,
):
    candidates = get_csv_candidates(
        session,
        fund["page_url"],
    )

    errors = []

    for url in candidates:
        try:
            response = session.get(url, timeout=(15, 90))
            response.raise_for_status()

            frame = parse_ishares_csv(
                response.content,
                fund["name"],
                response.url,
            )

            return frame, response.content

        except (
            requests.RequestException,
            ValueError,
            csv.Error,
        ) as exc:
            errors.append(f"{url}\n{exc}")

    raise RuntimeError(
        "Жодне посилання не повернуло придатний holdings CSV.\n"
        + "\n\n".join(errors)
    )


# ============================================================
# ЗБЕРЕЖЕННЯ
# ============================================================

def save_csv(frame: pd.DataFrame, path: Path):
    """
    Записує через тимчасовий файл, щоб не залишити
    наполовину записаний результат.
    """

    temporary_path = path.with_suffix(".tmp")

    frame.to_csv(
        temporary_path,
        index=False,
        encoding="utf-8-sig",
    )

    temporary_path.replace(path)

    if not path.is_file() or path.stat().st_size == 0:
        raise RuntimeError(f"Не вдалося створити файл: {path}")


def safe_filename(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "_", name).strip()


# ============================================================
# ГОЛОВНА ФУНКЦІЯ
# ============================================================

def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    logging.basicConfig(
        filename=OUTPUT_DIR / "download.log",
        level=logging.INFO,
        encoding="utf-8",
        format="%(asctime)s %(levelname)s %(message)s",
    )

    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    session = create_session()

    frames = []
    report_rows = []

    print(f"Папка результатів: {OUTPUT_DIR}")
    print(f"Заплановано ETF: {len(FUNDS)}")

    try:
        for number, fund in enumerate(FUNDS, start=1):
            name = fund["name"]

            print(f"\n[{number}/{len(FUNDS)}] Завантажую: {name}")

            try:
                frame, raw_content = download_fund(session, fund)

                raw_path = (
                    RAW_DIR
                    / f"{run_id}_{safe_filename(name)}.csv"
                )
                raw_path.write_bytes(raw_content)

                frames.append(frame)

                # Після кожного успіху зберігаємо проміжний
                # результат. Він завжди позначений PARTIAL.
                partial_path = (
                    OUTPUT_DIR
                    / f"holdings_{run_id}_PARTIAL.csv"
                )

                save_csv(
                    pd.concat(frames, ignore_index=True),
                    partial_path,
                )

                weight_sum = float(frame["відсоток"].sum())
                data_date = str(frame["дата_даних"].iloc[0])

                print(
                    f"  Отримано акцій: {len(frame)}; "
                    f"сума їхніх ваг: {weight_sum:.2f}%"
                )
                print(f"  Дата даних: {data_date or 'не вказана'}")

                report_rows.append({
                    "фонд": name,
                    "статус": "OK",
                    "кількість_акцій": len(frame),
                    "сума_ваг_акцій": weight_sum,
                    "дата_даних": data_date,
                    "помилка": "",
                })

                logging.info("OK: %s; rows=%s", name, len(frame))

            except Exception as exc:
                print(f"  ПОМИЛКА: {exc}")
                logging.exception("Не вдалося обробити %s", name)

                report_rows.append({
                    "фонд": name,
                    "статус": "ERROR",
                    "кількість_акцій": 0,
                    "сума_ваг_акцій": "",
                    "дата_даних": "",
                    "помилка": str(exc),
                })

            time.sleep(1)

    finally:
        session.close()

    # Звіт створюється навіть тоді, коли всі ETF завершилися помилкою.
    report_path = OUTPUT_DIR / f"report_{run_id}.csv"
    save_csv(pd.DataFrame(report_rows), report_path)

    print("\n" + "=" * 60)
    print(f"Звіт: {report_path}")

    if not frames:
        print("CSV з акціями не створено: жоден ETF не завантажено.")
        print(f"Докладні помилки: {OUTPUT_DIR / 'download.log'}")
        raise SystemExit(1)

    result = pd.concat(frames, ignore_index=True)
    all_successful = len(frames) == len(FUNDS)

    suffix = "COMPLETE" if all_successful else "PARTIAL"
    output_path = OUTPUT_DIR / f"holdings_{run_id}_{suffix}.csv"

    save_csv(result, output_path)

    print(f"CSV збережено: {output_path}")
    print(f"Файл існує: {output_path.is_file()}")
    print(f"Розмір файлу: {output_path.stat().st_size:,} байт")
    print(f"Кількість рядків: {len(result)}")
    print(f"Успішно завантажено ETF: {len(frames)}/{len(FUNDS)}")

    if not all_successful:
        print(
            "УВАГА: результат неповний. Не використовуйте його "
            "як склад усього портфеля з 10 ETF."
        )

    print(
        "Дати holdings можуть відрізнятися між фондами. "
        "Перевірте колонку дата_даних перед порівнянням."
    )


if __name__ == "__main__":
    try:
        main()
    except PermissionError as exc:
        print(
            "\nНемає доступу до файлу або папки. "
            "Закрийте CSV в Excel і перевірте права запису."
        )
        print(exc)
        raise SystemExit(1)