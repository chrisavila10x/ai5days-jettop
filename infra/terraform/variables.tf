variable "project_id" {
  type        = string
  description = "Target Google Cloud project ID for provisioning the ADK Podcast Swarm."
}

variable "region" {
  type        = string
  default     = "us-central1"
  description = "Primary Google Cloud region for Vertex AI, Cloud Run, and GCS."
}

variable "gemini_api_key_secret_name" {
  type        = string
  default     = "gemini-api-key"
  description = "Secret Manager secret ID storing the Gemini API key."
}

variable "bucket_suffix" {
  type        = string
  default     = "latam-ai-podcast-portal"
  description = "Suffix appended to project_id for the GCS podcast portal bucket."
}

variable "container_image" {
  type        = string
  default     = "us-central1-docker.pkg.dev/your-gcp-project-id/latam-ai-podcast-swarm/app:latest"
  description = "Container image URI deployed to Cloud Run."
}
