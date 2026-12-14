import os
import re
import gzip
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

SKY_UK_SOURCE = "https://www.open-epg.com/files/unitedkingdom.xml.gz"

ALL_IT_AND_MULTI_SOURCES = [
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

FIXED_EPG_SOURCE = "https://raw.githubusercontent.com/melfis-jpg/Loghi/refs/heads/main/epg.xml"

OUTPUT_FILE = "Epg-Unificato.xml"
KEEP_DAYS_BACK = 0
KEEP_DAYS_FORWARD = 2
MAX_PROGS_PER_CHANNEL = 30
MAX_SKY_UK_PROGS = 60
MAX_FILE_SIZE_MB = 40.0

SKY_UK_ID = "SkySportsFootball.uk"
SKY_UK_ICON = "https://images.open-epg.com/x469.png"


def normalize_name(text):
    if not text:
        return ""
    text = str(text).lower().strip()
    text = re.sub(r"\.(it|uk|ch|de|fr|es|us|be)$", "", text)
    text = re.sub(r"\b(hd|fhd|uhd|4k|sd|plus|\+|it|ita)\b", "", text)
    text = re.sub(r"[^a-z0-9]+", "", text)
    return text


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


def download_and_parse_xml(url, timeout=20):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw_data = response.read()

        if url.lower().endswith(".gz") or raw_data[:2] == b"\x1f\x8b":
            xml_text = gzip.decompress(raw_data).decode("utf-8", errors="ignore")
        else:
            xml_text = raw_data.decode("utf-8", errors="ignore")

        xml_text = xml_text.lstrip("\ufeff").strip()
        if not xml_text.startswith("<"):
            raise ValueError("Risposta non XML")

        return ET.fromstring(xml_text)
    except Exception as e:
        print(f"Avviso download/parsing {url}: {e}")
        return None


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


def ingest_fixed_epg(
    source,
    root,
    seen_channels,
    protected_channel_ids,
    fixed_progs,
):
    for channel in source.findall("channel"):
        ch_id = (channel.get("id") or "").strip()
        if not ch_id:
            continue
        c_key = ch_id.lower()
        protected_channel_ids.add(c_key)

        if c_key not in seen_channels:
            seen_channels.add(c_key)
            ch_copy = ET.SubElement(root, "channel", attrib={"id": ch_id})
            display_names = [
                (dn.text or "").strip()
                for dn in channel.findall("display-name")
                if (dn.text or "").strip()
            ]
            if display_names:
                for dn_text in display_names[:2]:
                    dn_elem = ET.SubElement(ch_copy, "display-name")
                    dn_elem.text = dn_text
            else:
                ET.SubElement(ch_copy, "display-name").text = ch_id
            icon_elem = channel.find("icon")
            if icon_elem is not None and (icon_elem.get("src") or "").strip():
                ET.SubElement(ch_copy, "icon", attrib={"src": icon_elem.get("src").strip()})

    for programme in source.findall("programme"):
        ch_ref = (programme.get("channel") or "").strip()
        if not ch_ref:
            continue
        protected_channel_ids.add(ch_ref.lower())
        fixed_progs.append(clone_programme(programme, ch_ref))


def ingest_source(
    source,
    root,
    seen_channels,
    protected_channel_ids,
    norm_to_canonical_id,
    source_id_to_canonical,
    per_channel_kept,
    sky_uk_progs,
    other_progs,
    min_dt,
    max_dt,
    allow_sky_uk=False,
):
    for channel in source.findall("channel"):
        raw_ch_id = (channel.get("id") or "").strip()
        display_names = [
            (dn.text or "").strip()
            for dn in channel.findall("display-name")
            if (dn.text or "").strip()
        ]
        fallback_label = display_names[0] if display_names else raw_ch_id
        norm_key = normalize_name(fallback_label) or normalize_name(raw_ch_id)

        if not raw_ch_id and not norm_key:
            continue

        if raw_ch_id.lower() == SKY_UK_ID.lower():
            if not allow_sky_uk:
                continue
            canonical_id = SKY_UK_ID
            source_id_to_canonical[raw_ch_id.lower()] = SKY_UK_ID
            if canonical_id.lower() not in seen_channels:
                seen_channels.add(canonical_id.lower())
                ch_copy = ET.SubElement(root, "channel", attrib={"id": canonical_id})
                dn_elem = ET.SubElement(ch_copy, "display-name")
                dn_elem.text = display_names[0] if display_names else "Sky Sports Football.uk"
                icon_elem = channel.find("icon")
                icon_src = (icon_elem.get("src") if icon_elem is not None else "") or SKY_UK_ICON
                ET.SubElement(ch_copy, "icon", attrib={"src": icon_src})
            continue

        if raw_ch_id and raw_ch_id.lower() in protected_channel_ids:
            source_id_to_canonical[raw_ch_id.lower()] = raw_ch_id
            continue

        if raw_ch_id and raw_ch_id.lower() in seen_channels:
            canonical_id = raw_ch_id
        elif norm_key and norm_key in norm_to_canonical_id:
            canonical_id = norm_to_canonical_id[norm_key]
        else:
            canonical_id = raw_ch_id if raw_ch_id else f"auto_{norm_key}.it"

        if canonical_id.lower() in protected_channel_ids:
            continue

        if norm_key and norm_key not in norm_to_canonical_id:
            norm_to_canonical_id[norm_key] = canonical_id

        if raw_ch_id:
            source_id_to_canonical[raw_ch_id.lower()] = canonical_id

        for dn in display_names:
            dn_norm = normalize_name(dn)
            if dn_norm and dn_norm not in norm_to_canonical_id:
                norm_to_canonical_id[dn_norm] = canonical_id

        if canonical_id.lower() not in seen_channels:
            seen_channels.add(canonical_id.lower())
            ch_copy = ET.SubElement(root, "channel", attrib={"id": canonical_id})
            if display_names:
                for dn_text in display_names[:2]:
                    dn_elem = ET.SubElement(ch_copy, "display-name")
                    dn_elem.text = dn_text
            else:
                dn_elem = ET.SubElement(ch_copy, "display-name")
                dn_elem.text = canonical_id

    for programme in source.findall("programme"):
        if not is_programme_in_window(programme, min_dt, max_dt):
            continue
        raw_ref = (programme.get("channel") or "").strip()
        if not raw_ref:
            continue

        if raw_ref.lower() == SKY_UK_ID.lower():
            if allow_sky_uk and len(sky_uk_progs) < MAX_SKY_UK_PROGS:
                sky_uk_progs.append(clone_programme(programme, SKY_UK_ID))
            continue

        if raw_ref.lower() in protected_channel_ids:
            continue

        canonical_ref = source_id_to_canonical.get(
            raw_ref.lower(),
            norm_to_canonical_id.get(normalize_name(raw_ref), raw_ref),
        )
        c_key = canonical_ref.lower()
        if c_key in protected_channel_ids:
            continue

        kept = per_channel_kept.get(c_key, 0)
        if kept >= MAX_PROGS_PER_CHANNEL:
            continue
        per_channel_kept[c_key] = kept + 1
        other_progs.append(clone_programme(programme, canonical_ref))


def generate_unified_epg():
    root = ET.Element("tv", attrib={"generator-info-name": "Epg-Unificato"})
    now = datetime.now()
    min_dt = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=KEEP_DAYS_BACK)
    max_dt = now.replace(hour=23, minute=59, second=59, microsecond=0) + timedelta(days=KEEP_DAYS_FORWARD + 1)

    seen_channels = set()
    protected_channel_ids = set()
    norm_to_canonical_id = {}
    source_id_to_canonical = {}
    per_channel_kept = {}
    fixed_progs = []
    sky_uk_progs = []
    other_progs = []

    # 1) Canali fissi dal tuo epg.xml su GitHub (protetti da sovrascritture)
    fixed_source = download_and_parse_xml(FIXED_EPG_SOURCE)
    if fixed_source is not None:
        ingest_fixed_epg(
            fixed_source,
            root,
            seen_channels,
            protected_channel_ids,
            fixed_progs,
        )
    print(f"Canali fissi protetti: {len(protected_channel_ids)} | Programmi fissi: {len(fixed_progs)}")

    # 2) Sky Sports Football UK esclusivamente da unitedkingdom.xml.gz
    uk_source = download_and_parse_xml(SKY_UK_SOURCE)
    if uk_source is not None:
        ingest_source(
            uk_source,
            root,
            seen_channels,
            protected_channel_ids,
            norm_to_canonical_id,
            source_id_to_canonical,
            per_channel_kept,
            sky_uk_progs,
            other_progs,
            min_dt,
            max_dt,
            allow_sky_uk=True,
        )
    print(f"Programmi {SKY_UK_ID}: {len(sky_uk_progs)}")

    # 3) Tutte le sorgenti IT e multi-fonte insieme
    for url in ALL_IT_AND_MULTI_SOURCES:
        source = download_and_parse_xml(url)
        if source is None:
            continue
        ingest_source(
            source,
            root,
            seen_channels,
            protected_channel_ids,
            norm_to_canonical_id,
            source_id_to_canonical,
            per_channel_kept,
            sky_uk_progs,
            other_progs,
            min_dt,
            max_dt,
            allow_sky_uk=False,
        )

    for p in fixed_progs:
        root.append(p)
    for p in sky_uk_progs:
        root.append(p)
    for p in other_progs:
        root.append(p)

    # Limite dimensione file: preserva fissi e Sky UK, riduce other_progs se necessario
    max_bytes = int(MAX_FILE_SIZE_MB * 1024 * 1024)
    batch_size = 500
    current_bytes = len(ET.tostring(root, encoding="utf-8"))
    while current_bytes > max_bytes:
        all_progs = root.findall("programme")
        if len(all_progs) <= 100:
            break
        removed_in_batch = 0
        for idx in range(len(all_progs) - 1, -1, -1):
            cand = all_progs[idx]
            ch_low = (cand.get("channel") or "").strip().lower()
            if ch_low != SKY_UK_ID.lower() and ch_low not in protected_channel_ids:
                root.remove(cand)
                removed_in_batch += 1
                if removed_in_batch >= batch_size:
                    break
        if removed_in_batch == 0:
            break
        current_bytes = len(ET.tostring(root, encoding="utf-8"))

    tree = ET.ElementTree(root)
    tree.write(OUTPUT_FILE, encoding="utf-8", xml_declaration=True)
    size_mb = os.path.getsize(OUTPUT_FILE) / (1024 * 1024)
    print(f"Generato {OUTPUT_FILE} ({size_mb:.2f} MB)")


if __name__ == "__main__":
    generate_unified_epg()
