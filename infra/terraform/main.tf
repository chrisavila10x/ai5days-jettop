terraform {
  required_version = ">= 1.6.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

locals {
  required_apis = toset([
    "aiplatform.googleapis.com",
    "run.googleapis.com",
    "secretmanager.googleapis.com",
    "dlp.googleapis.com",
    "texttospeech.googleapis.com",
    "cloudtrace.googleapis.com",
    "logging.googleapis.com",
    "artifactregistry.googleapis.com",
    "storage.googleapis.com",
  ])
}

resource "google_project_service" "enabled_apis" {
  for_each           = local.required_apis
  project            = var.project_id
  service            = each.value
  disable_on_destroy = false
}

# Least-privilege workload service account for the ADK Podcast Swarm
resource "google_service_account" "podcast_swarm_sa" {
  account_id   = "latam-ai-podcast-swarm"
  display_name = "LATAM AI Podcast ADK Multi-Agent Swarm"
  description  = "Least-privilege identity for ADK agents, Secret Manager, DLP, TTS, and GCS."
}

resource "google_project_iam_member" "sa_roles" {
  for_each = toset([
    "roles/aiplatform.user",
    "roles/secretmanager.secretAccessor",
    "roles/dlp.user",
    "roles/cloudtrace.agent",
    "roles/logging.logWriter",
  ])
  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.podcast_swarm_sa.email}"
}

# Secret Manager container (populate secret version out-of-band; never hardcode in IaC)
resource "google_secret_manager_secret" "gemini_api_key" {
  secret_id = var.gemini_api_key_secret_name

  replication {
    auto {}
  }

  depends_on = [google_project_service.enabled_apis]
}

# GCS bucket for published podcast audio, cover artwork, and static web portal
resource "google_storage_bucket" "podcast_portal_bucket" {
  name                        = "${var.project_id}-${var.bucket_suffix}"
  location                    = var.region
  uniform_bucket_level_access = true
  force_destroy               = false

  website {
    main_page_suffix = "index.html"
    not_found_page   = "index.html"
  }

  versioning {
    enabled = true
  }

  depends_on = [google_project_service.enabled_apis]
}

resource "google_storage_bucket_iam_member" "sa_bucket_writer" {
  bucket = google_storage_bucket.podcast_portal_bucket.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.podcast_swarm_sa.email}"
}

# Artifact Registry repository for container images
resource "google_artifact_registry_repository" "podcast_swarm_repo" {
  location      = var.region
  repository_id = "latam-ai-podcast-swarm"
  description   = "Container images for the LATAM AI Podcast Google ADK Swarm"
  format        = "DOCKER"

  depends_on = [google_project_service.enabled_apis]
}

# Cloud Run service hosting the ADK API server & static podcast portal
resource "google_cloud_run_v2_service" "podcast_swarm_service" {
  name     = "latam-ai-podcast-swarm"
  location = var.region
  ingress  = "INGRESS_TRAFFIC_ALL"

  template {
    service_account = google_service_account.podcast_swarm_sa.email

    containers {
      image = var.container_image

      env {
        name  = "GOOGLE_CLOUD_PROJECT"
        value = var.project_id
      }
      env {
        name  = "GOOGLE_CLOUD_LOCATION"
        value = var.region
      }
      env {
        name  = "GOOGLE_GENAI_USE_VERTEXAI"
        value = "TRUE"
      }
      env {
        name  = "USE_SECRET_MANAGER"
        value = "true"
      }
      env {
        name  = "ENABLE_CLOUD_DLP"
        value = "true"
      }
      env {
        name  = "MAX_EPISODES_TO_GENERATE"
        value = "2"
      }
      env {
        name = "GOOGLE_API_KEY"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.gemini_api_key.secret_id
            version = "latest"
          }
        }
      }
    }
  }

  depends_on = [google_project_service.enabled_apis]
}
