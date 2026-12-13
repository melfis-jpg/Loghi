import os
import re
import gzip
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta

EPG_SOURCES = [
    "https://www.open-epg.com/files/unitedkingdom.xml.gz",
    "https://iptv-epg.org/files/epg-it.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_IT1.xml.gz",
    "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/refs/heads/master/SamsungTVPlus/it.xml",
    "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/refs/heads/master/PlutoTV/it.xml",
    "https://epgshare01.online/epgshare01/epg_ripper_PLEX1.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_CH1.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_DUMMY_CHANNELS.xml.gz",
    "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/refs/heads/master/world/epg.xml",
    "https://www.epgitalia.tv/guide2",
    "https://epgshare01.online/epgshare01/epg_ripper_RAKUTEN1.xml.gz",
]

KEEP_DAYS_BACK = 0
KEEP_DAYS_FORWARD = 2
MAX_PROGS_PER_CHANNEL = 200
MAX_SKY_UK_PROGS = 120
MAX_FILE_SIZE_MB = 40.0
MAX_WORKERS = 6
DOWNLOAD_TIMEOUT = 12

SKY_UK_ID = "SkySportsFootball.uk"
SKY_UK_ICON = "https://images.open-epg.com/x469.png"

EXPLICIT_FALLBACK_CHANNELS = {
    "Bernard.it": {
        "name": "Bernard",
        "shows": [
            ("Bernard - Episodi Classici", "Le comiche avventure dell'orso polare più sbadato della TV."),
            ("Bernard - Sport & Avventura", "Gaffe, sfide e situazioni esilaranti con Bernard e i suoi amici."),
            ("Bernard - Vacanze & Imprevisti", "Viaggi e imprevisti sempre fuori controllo per l'orso Bernard."),
            ("Bernard - Maratona Animazione", "Selezione di episodi d'animazione per tutta la famiglia."),
        ],
    },
}


def parse_xmltv_date(date_str):
    if not date_str:
        return None
    m = re.match(r"^(\d{14})", str(date_str).strip())
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y%m%d%H%M%S")
    except ValueError:
        return None


def is_programme_in_window(programme, min_dt, max_dt):
    start_dt = parse_xmltv_date(programme.get("start"))
    stop_dt = parse_xmltv_date(programme.get("stop"))
    if start_dt is None and stop_dt is None:
        return True
    effective_stop = stop_dt or start_dt
    effective_start = start_dt or stop_dt
    return effective_stop >= min_dt and effective_start <= max_dt


def download_source(url, timeout=DOWNLOAD_TIMEOUT):
    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; EPGFetcher/1.0)",
                "Accept-Encoding": "gzip",
            },
        )
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw_data = response.read()

        if url.lower().endswith(".gz") or raw_data[:2] == b"\x1f\x8b":
            xml_bytes = gzip.decompress(raw_data)
        else:
            xml_bytes = raw_data

        xml_bytes = xml_bytes.lstrip(b"\xef\xbb\xbf").lstrip()
        if not xml_bytes.startswith(b"<"):
            raise ValueError("Risposta non XML")

        return url, xml_bytes, None
    except Exception as e:
        return url, None, str(e)


def clone_programme(programme, target_ch_id):
    prog_attrib = {
        k: v for k, v in programme.attrib.items() if k != "channel" and v is not None
    }
    prog_attrib["channel"] = target_ch_id
    prog_copy = ET.Element("programme", attrib=prog_attrib)

    for child in programme:
        if not isinstance(child.tag, str) or not child.tag.strip():
            continue
        c_attrib = {k: v for k, v in child.attrib.items() if isinstance(k, str) and v is not None}
        child_copy = ET.SubElement(prog_copy, child.tag.strip(), attrib=c_attrib)
        child_copy.text = child.text
        for sub in child:
            if not isinstance(sub.tag, str) or not sub.tag.strip():
                continue
            s_attrib = {k: v for k, v in sub.attrib.items() if isinstance(k, str) and v is not None}
            sub_copy = ET.SubElement(child_copy, sub.tag.strip(), attrib=s_attrib)
            sub_copy.text = sub.text

    return prog_copy


def add_programme(root, ch_id, start_dt, stop_dt, title, desc):
    prog = ET.SubElement(
        root,
        "programme",
        attrib={
            "start": start_dt.strftime("%Y%m%d%H%M%S +0100"),
            "stop": stop_dt.strftime("%Y%m%d%H%M%S +0100"),
            "channel": ch_id,
        },
    )
    ET.SubElement(prog, "title", attrib={"lang": "it"}).text = title
    ET.SubElement(prog, "desc", attrib={"lang": "it"}).text = desc


def stream_parse_source(xml_bytes, root, seen_channels, per_channel_kept, sky_uk_progs, other_progs, min_dt, max_dt):
    import io

    context = ET.iterparse(io.BytesIO(xml_bytes), events=("end",))
    for _, elem in context:
        tag = elem.tag
        if tag == "channel":
            raw_ch_id = (elem.get("id") or "").strip()
            if raw_ch_id and raw_ch_id.lower() not in seen_channels:
                seen_channels.add(raw_ch_id.lower())
                ch_copy = ET.SubElement(root, "channel", attrib={"id": raw_ch_id})
                display_names = [
                    (dn.text or "").strip()
                    for dn in elem.findall("display-name")
                    if (dn.text or "").strip()
                ]
                if display_names:
                    for dn_text in display_names[:3]:
                        ET.SubElement(ch_copy, "display-name").text = dn_text
                else:
                    ET.SubElement(ch_copy, "display-name").text = raw_ch_id

                icon_elem = elem.find("icon")
                if icon_elem is not None and icon_elem.get("src"):
                    ET.SubElement(ch_copy, "icon", attrib={"src": icon_elem.get("src")})
            elem.clear()

        elif tag == "programme":
            if is_programme_in_window(elem, min_dt, max_dt):
                raw_ref = (elem.get("channel") or "").strip()
                if raw_ref:
                    if raw_ref.lower() == SKY_UK_ID.lower():
                        if len(sky_uk_progs) < MAX_SKY_UK_PROGS:
                            sky_uk_progs.append(clone_programme(elem, SKY_UK_ID))
                    else:
                        c_key = raw_ref.lower()
                        kept = per_channel_kept.get(c_key, 0)
                        if kept < MAX_PROGS_PER_CHANNEL:
                            per_channel_kept[c_key] = kept + 1
                            other_progs.append(clone_programme(elem, raw_ref))
            elem.clear()


def generate_epg():
    root = ET.Element("tv", attrib={"generator-info-name": "Ultimate-Hybrid-EPG"})
    now = datetime.now()
    min_dt = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=KEEP_DAYS_BACK)
    max_dt = now.replace(hour=23, minute=59, second=59, microsecond=0) + timedelta(days=KEEP_DAYS_FORWARD)

    seen_channels = set()
    per_channel_kept = {}
    sky_uk_progs = []
    other_progs = []

    downloaded = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = [executor.submit(download_source, url) for url in EPG_SOURCES]
        for future in as_completed(futures):
            url, xml_bytes, err = future.result()
            if err or xml_bytes is None:
                print(f"Avviso download {url}: {err}")
            else:
                downloaded.append((url, xml_bytes))

    for url, xml_bytes in downloaded:
        try:
            stream_parse_source(
                xml_bytes,
                root,
                seen_channels,
                per_channel_kept,
                sky_uk_progs,
                other_progs,
                min_dt,
                max_dt,
            )
        except Exception as e:
            print(f"Errore parsing {url}: {e}")

    print(f"Programmi raccolti per {SKY_UK_ID}: {len(sky_uk_progs)}")

    for ch_id, data in EXPLICIT_FALLBACK_CHANNELS.items():
        if ch_id.lower() not in seen_channels:
            seen_channels.add(ch_id.lower())
            ch_elem = ET.SubElement(root, "channel", attrib={"id": ch_id})
            ET.SubElement(ch_elem, "display-name", attrib={"lang": "it"}).text = data["name"]

        for day in range(-1, KEEP_DAYS_FORWARD + 1):
            for i, (title, desc) in enumerate(data["shows"]):
                start_time = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(
                    days=day, hours=i * 6
                )
                stop_time = start_time + timedelta(hours=6)
                if stop_time > now:
                    add_programme(root, ch_id, start_time, stop_time, title, desc)

    for p in sky_uk_progs:
        root.append(p)
    for p in other_progs:
        root.append(p)

    # Rimozione mirata senza ri-serializzare l'intero XML a ogni passo
    max_bytes = int(MAX_FILE_SIZE_MB * 1024 * 1024)
    all_progs = root.findall("programme")
    removable = [
        p for p in all_progs if (p.get("channel") or "").strip().lower() != SKY_UK_ID.lower()
    ]
    estimated_bytes = sum(len(ET.tostring(el, encoding="utf-8")) for el in root)
    while estimated_bytes > max_bytes and removable:
        chunk = removable[-500:]
        del removable[-500:]
        for p in chunk:
            estimated_bytes -= len(ET.tostring(p, encoding="utf-8"))
            root.remove(p)

    output_file = "epg.xml"
    tree = ET.ElementTree(root)
    tree.write(output_file, encoding="utf-8", xml_declaration=True)
    size_mb = os.path.getsize(output_file) / (1024 * 1024)
    print(f"File {output_file} generato! Canali: {len(seen_channels)} | Dimensione: {size_mb:.2f} MB")


if __name__ == "__main__":
    generate_epg()
