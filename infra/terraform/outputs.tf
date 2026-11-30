output "service_account_email" {
  description = "Least-privilege service account email for the ADK swarm."
  value       = google_service_account.podcast_swarm_sa.email
}

output "podcast_portal_bucket_name" {
  description = "GCS bucket storing podcast cover art, audio, and web portal assets."
  value       = google_storage_bucket.podcast_portal_bucket.name
}

output "cloud_run_service_uri" {
  description = "Public Cloud Run URI serving the ADK API / Podcast Portal."
  value       = google_cloud_run_v2_service.podcast_swarm_service.uri
}
