import csv
import json
from database_manager import DatabaseManager


def safe_json(value):
    if value is None:
        return ""
    try:
        return json.dumps(value, ensure_ascii=False)
    except Exception:
        return str(value)


def build_contacts_by_query(contacts):
    """
    Build:
      query_hash -> [contact, contact, ...]
    based on ContactProfile.search_queries (JSON list).
    """
    mapping = {}
    for c in contacts:
        hashes = c.search_queries or []
        if not isinstance(hashes, list):
            continue

        for qh in hashes:
            mapping.setdefault(qh, []).append(c)

    return mapping


def export_all_data(output_csv="all_data_export.csv", history_limit=1000000, contacts_limit=1000000):
    db = DatabaseManager()

    searches = db.get_search_history(limit=history_limit)
    contacts = db.get_all_contacts(limit=contacts_limit)

    contacts_by_query = build_contacts_by_query(contacts)

    headers = [
        # Search-level columns
        "query_hash",
        "natural_language_query",
        "contact_count",
        "api_called",
        "created_at",
        "last_accessed",
        "query_params_json",
        "apollo_url",

        # Contact-level columns
        "apollo_id",
        "first_name",
        "last_name",
        "name",
        "title",
        "organization_name",
        "location",
        "email_status",
        "linkedin_url",
        "twitter_url",
        "github_url",
        "facebook_url",
        "photo_url",
        "headline",
        "contact_created_at",
        "contact_updated_at",
        "contact_search_queries_json",
        "contact_raw_data_json",
    ]

    rows_written = 0

    with open(output_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()

        for s in searches:
            linked_contacts = contacts_by_query.get(s.query_hash, [])

            # If no contacts linked, still write one row for the query
            if not linked_contacts:
                writer.writerow({
                    "query_hash": s.query_hash,
                    "natural_language_query": s.natural_language_query or "",
                    "contact_count": s.contact_count or 0,
                    "api_called": s.api_called,
                    "created_at": str(s.created_at) if s.created_at else "",
                    "last_accessed": str(s.last_accessed) if s.last_accessed else "",
                    "query_params_json": safe_json(s.query_params),
                    "apollo_url": s.apollo_url or "",

                    "apollo_id": "",
                    "first_name": "",
                    "last_name": "",
                    "name": "",
                    "title": "",
                    "organization_name": "",
                    "location": "",
                    "email_status": "",
                    "linkedin_url": "",
                    "twitter_url": "",
                    "github_url": "",
                    "facebook_url": "",
                    "photo_url": "",
                    "headline": "",
                    "contact_created_at": "",
                    "contact_updated_at": "",
                    "contact_search_queries_json": "",
                    "contact_raw_data_json": "",
                })
                rows_written += 1
                continue

            # Write one row per (query, contact)
            for c in linked_contacts:
                writer.writerow({
                    "query_hash": s.query_hash,
                    "natural_language_query": s.natural_language_query or "",
                    "contact_count": s.contact_count or 0,
                    "api_called": s.api_called,
                    "created_at": str(s.created_at) if s.created_at else "",
                    "last_accessed": str(s.last_accessed) if s.last_accessed else "",
                    "query_params_json": safe_json(s.query_params),
                    "apollo_url": s.apollo_url or "",

                    "apollo_id": c.apollo_id or "",
                    "first_name": c.first_name or "",
                    "last_name": c.last_name or "",
                    "name": c.name or "",
                    "title": c.title or "",
                    "organization_name": c.organization_name or "",
                    "location": c.location or "",
                    "email_status": c.email_status or "",
                    "linkedin_url": c.linkedin_url or "",
                    "twitter_url": c.twitter_url or "",
                    "github_url": c.github_url or "",
                    "facebook_url": c.facebook_url or "",
                    "photo_url": c.photo_url or "",
                    "headline": c.headline or "",
                    "contact_created_at": str(c.created_at) if c.created_at else "",
                    "contact_updated_at": str(c.updated_at) if c.updated_at else "",
                    "contact_search_queries_json": safe_json(c.search_queries),
                    "contact_raw_data_json": safe_json(c.raw_data),
                })
                rows_written += 1

    print(f"Export complete: {output_csv}")
    print(f"Searches: {len(searches)}")
    print(f"Contacts: {len(contacts)}")
    print(f"Rows written: {rows_written}")


if __name__ == "__main__":
    export_all_data()