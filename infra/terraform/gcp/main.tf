# INCEPTIQ on GCP (PRD 06 §4, 15 §8). One root module; iq-dev and iq-demo differ only by variables and state.
locals {
  name          = "iq-${var.environment}"
  is_demo       = var.environment == "demo"
  registry      = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.images.repository_id}"
  api_image     = "${local.registry}/api:${var.image_tag}"
  sandbox_image = "${local.registry}/sandbox:${var.image_tag}"

  # With a domain, one origin serves the site and /api/* through the load balancer.
  # Without one, there is no load balancer at all: the api answers on its own Cloud Run
  # address (deterministic, so nothing here reads the service's own uri) and the site
  # has nowhere same-origin to be served from (README).
  has_domain = var.domain != null && var.domain != ""
  lb_count   = local.has_domain ? 1 : 0
  api_url    = "https://${local.name}-api-${data.google_project.this.number}.${var.region}.run.app"
  public_url = local.has_domain ? "https://${var.domain}" : local.api_url

  # Created empty: add a version (README) before the first full apply. Claude runs on
  # Vertex (config/models.yaml), so no provider key is stored here: the runtime account's
  # roles/aiplatform.user is the whole credential.
  manual_secrets = {
    UI_AUTH_USERS_JSON = "ui-auth-users-json"
  }
  secret_env = merge(
    { DATABASE_URL = google_secret_manager_secret.database_url.secret_id },
    { for env, s in google_secret_manager_secret.manual : env => s.secret_id },
  )
  # Names must match core/settings.py.
  backend_env = {
    ENVIRONMENT          = var.environment
    GOOGLE_CLOUD_PROJECT = var.project_id
    SNAPSHOT_BUCKET      = google_storage_bucket.snapshots.name
    # The queue (ADR 0004 §4): saq on Memorystore, reached over the VPC. Required by the
    # api and the worker alike; there is no in-process fallback.
    REDIS_URL = "redis://${google_redis_instance.queue.host}:${google_redis_instance.queue.port}/0"
    # config/models.vertex.yaml, whose one variable is GCP_PROJECT. core/llm checks it at
    # boot, so an unset one stops the service rather than failing on the first model call.
    IQ_MODELS   = "vertex"
    GCP_PROJECT = var.project_id
    # The code index's text.db per commit (ADR 0018), and the worker's cache of it: the
    # image makes /index-cache, which Cloud Run keeps in memory. IQ_INDEX_RUNNER is left
    # unset on purpose (ADR 0018 P4): the worker refuses to boot until someone sets
    # `local` knowingly (it then clones source into memory while a sync runs: about
    # 1.1 GB of scratch for two syncs, plus about 1.2 GB per indexer; README) or builds
    # phase 3's job.
    IQ_INDEX_BUCKET    = google_storage_bucket.index.name
    IQ_INDEX_CACHE_DIR = "/index-cache"
    # OAuth callbacks are built on it; outside a local run it is required, and
    # forwarded headers are never read (core/api/deps.py).
    IQ_PUBLIC_URL = local.public_url
    # ADR 0018 P.4: unset, a worker with a code plugin refuses to boot. `local` means
    # a sync clones and indexes in the worker's own scratch, removed after each run.
    IQ_INDEX_RUNNER = var.index_runner
  }
}

resource "google_project_service" "apis" {
  for_each = toset([
    "run.googleapis.com", "artifactregistry.googleapis.com", "iam.googleapis.com", "iamcredentials.googleapis.com",
    "sts.googleapis.com", "secretmanager.googleapis.com", "sqladmin.googleapis.com", "redis.googleapis.com",
    "servicenetworking.googleapis.com", "logging.googleapis.com", "aiplatform.googleapis.com",
    "storage.googleapis.com", "compute.googleapis.com", "cloudkms.googleapis.com",
  ])
  service            = each.value
  disable_on_destroy = false
}

resource "google_artifact_registry_repository" "images" {
  repository_id = "inceptiq"
  location      = var.region
  format        = "DOCKER"
  depends_on    = [google_project_service.apis]
}

# ---------------------------------------------------------------- runtime identity (api, worker, jobs)
resource "google_service_account" "runtime" {
  account_id   = "${local.name}-run"
  display_name = "INCEPTIQ ${var.environment} runtime"
}

resource "google_project_iam_member" "runtime" {
  for_each = toset(["roles/cloudsql.client", "roles/aiplatform.user"])
  project  = var.project_id
  role     = each.value
  member   = "serviceAccount:${google_service_account.runtime.email}"
}

# PROTOLAB's code runner (ADR 0012 §2) holds no secret and reads no database: its own
# identity, with no project role at all, so a kernel escape inherits nothing.
resource "google_service_account" "sandbox" {
  account_id   = "${local.name}-sandbox"
  display_name = "INCEPTIQ ${var.environment} sandbox"
}

# ---------------------------------------------------------------- ledger, graph, vectors: Cloud SQL Postgres (pgvector is built in)
resource "random_password" "db" {
  length  = 32
  special = false
}

resource "google_sql_database_instance" "db" {
  name                = local.name
  database_version    = "POSTGRES_17"
  region              = var.region
  deletion_protection = local.is_demo
  settings {
    tier    = var.db_tier
    edition = "ENTERPRISE"
    backup_configuration { enabled = local.is_demo }
  }
  depends_on = [google_project_service.apis]
}

resource "google_sql_database" "app" {
  name     = "inceptiq"
  instance = google_sql_database_instance.db.name
}

resource "google_sql_user" "app" {
  name     = "inceptiq"
  instance = google_sql_database_instance.db.name
  password = random_password.db.result
}

# ---------------------------------------------------------------- secrets
resource "google_secret_manager_secret" "database_url" {
  secret_id = "${local.name}-database-url"
  replication {
    auto {}
  }
  depends_on = [google_project_service.apis]
}

resource "google_secret_manager_secret_version" "database_url" {
  secret      = google_secret_manager_secret.database_url.id
  secret_data = "postgresql+psycopg://inceptiq:${random_password.db.result}@/inceptiq?host=/cloudsql/${google_sql_database_instance.db.connection_name}"
}

resource "google_secret_manager_secret" "manual" {
  for_each  = local.manual_secrets
  secret_id = "${local.name}-${each.value}"
  replication {
    auto {}
  }
  depends_on = [google_project_service.apis]
}

resource "google_secret_manager_secret_iam_member" "runtime_reads" {
  for_each  = local.secret_env
  secret_id = each.value
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.runtime.email}"
}

# ---------------------------------------------------------------- the network: Direct VPC egress for Cloud Run (ADR 0004 §4, ADR 0012 §2)
# Two subnets, because they differ in one thing that matters: `run` has a route out
# through Cloud NAT (GitHub, Jira and Anaplan are read over the internet), `sandbox`
# has none. Private Google Access on both, so Vertex, Cloud Storage, Secret Manager
# and an internal Cloud Run URL are reachable without a public address.
resource "google_compute_network" "vpc" {
  name                    = local.name
  auto_create_subnetworks = false
  depends_on              = [google_project_service.apis]
}

resource "google_compute_subnetwork" "run" {
  name                     = "${local.name}-run"
  network                  = google_compute_network.vpc.id
  region                   = var.region
  ip_cidr_range            = "10.8.0.0/24" # Direct VPC egress takes one address per instance
  private_ip_google_access = true
}

# No NAT names this subnet, so nothing on it reaches the internet: the sandbox runs
# untrusted model-written code over untrusted records, and exfiltration is the risk.
resource "google_compute_subnetwork" "sandbox" {
  name                     = "${local.name}-sandbox"
  network                  = google_compute_network.vpc.id
  region                   = var.region
  ip_cidr_range            = "10.8.1.0/26"
  private_ip_google_access = true
}

# A reserved address, so the egress IP survives a NAT rebuild and a business can allow-list
# it on its database firewall (ADR 0013 §4; IQ_DB_ALLOWED_NETWORKS is still to set).
resource "google_compute_address" "nat" {
  name   = "${local.name}-nat"
  region = var.region
}

resource "google_compute_router" "nat" {
  name    = "${local.name}-nat"
  region  = var.region
  network = google_compute_network.vpc.id
}

resource "google_compute_router_nat" "nat" {
  name                               = "${local.name}-nat"
  router                             = google_compute_router.nat.name
  region                             = var.region
  nat_ip_allocate_option             = "MANUAL_ONLY"
  nat_ips                            = [google_compute_address.nat.self_link]
  source_subnetwork_ip_ranges_to_nat = "LIST_OF_SUBNETWORKS"
  subnetwork {
    name                    = google_compute_subnetwork.run.id
    source_ip_ranges_to_nat = ["ALL_IP_RANGES"]
  }
}

# ---------------------------------------------------------------- the queue: saq on Memorystore (ADR 0004 §4)
# Private to the VPC and unauthenticated: the network is the boundary, as it is for
# Cloud SQL. A password would be a secret the sandbox's neighbours could read.
resource "google_redis_instance" "queue" {
  name               = "${local.name}-queue"
  tier               = "BASIC"
  memory_size_gb     = var.redis_memory_gb
  region             = var.region
  authorized_network = google_compute_network.vpc.id
  connect_mode       = "DIRECT_PEERING"
  redis_version      = "REDIS_7_2"
  depends_on         = [google_project_service.apis]
}

# ---------------------------------------------------------------- raw snapshots
resource "google_storage_bucket" "snapshots" {
  name                        = "${var.project_id}-snapshots"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = !local.is_demo
  versioning { enabled = true } # the object generation is the source version (PRD 06 §4)
}

resource "google_storage_bucket_iam_member" "runtime_snapshots" {
  bucket = google_storage_bucket.snapshots.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.runtime.email}"
}

# The code index's own key (ADR 0018 P.6): one key per deployment, which has one org.
# GCP never deletes a key ring: after a destroy, import it before the next apply (README).
resource "google_kms_key_ring" "index" {
  name       = "code-index"
  location   = var.region
  depends_on = [google_project_service.apis]
  # GCP never deletes a key ring, so a plan that destroys it only drops it from state and
  # breaks the next apply; a destroy must `terraform state rm` it first (README).
  lifecycle { prevent_destroy = true }
}

resource "google_kms_crypto_key" "index" {
  name            = "code-index"
  key_ring        = google_kms_key_ring.index.id
  rotation_period = "7776000s" # 90 days
}

# The storage service agent is the only identity that uses the key; the runtime account
# needs no KMS role (the bucket's default key applies on the server).
data "google_storage_project_service_account" "gcs" {}

# The project number builds the api's deterministic Cloud Run URL (above).
data "google_project" "this" {}

resource "google_kms_crypto_key_iam_member" "gcs_index" {
  crypto_key_id = google_kms_crypto_key.index.id
  role          = "roles/cloudkms.cryptoKeyEncrypterDecrypter"
  member        = "serviceAccount:${data.google_storage_project_service_account.gcs.email_address}"
}

# The code index (ADR 0018): one immutable text.db per org, repo, commit and indexer,
# encrypted with the key above from the first object. No versioning (keys never change)
# and no soft delete, so Purge removes the source at once; 30 days from creation is ADR
# 0005 §8's TTL, and an expired head rebuilds on its next sync.
resource "google_storage_bucket" "index" {
  name                        = "${var.project_id}-code-index"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = !local.is_demo
  soft_delete_policy { retention_duration_seconds = 0 }
  encryption { default_kms_key_name = google_kms_crypto_key.index.id }
  lifecycle_rule {
    condition { age = 30 }
    action { type = "Delete" }
  }
  depends_on = [google_kms_crypto_key_iam_member.gcs_index] # no object with Google's key
}

# Objects only: no bucket or IAM admin. The api shares the account today (it never opens
# the index); a worker-only account is a production item.
resource "google_storage_bucket_iam_member" "runtime_index" {
  bucket = google_storage_bucket.index.name
  role   = "roles/storage.objectUser"
  member = "serviceAccount:${google_service_account.runtime.email}"
}

# ---------------------------------------------------------------- Cloud Run (PRD 06 §4)
# Three workloads, three shapes: the api is a service behind the load balancer, the
# worker is a worker pool (it runs `python -m core.worker` and serves no HTTP, ADR 0004
# §4), and the sandbox is a service with no way out (ADR 0012 §2).
resource "google_cloud_run_v2_service" "api" {
  name                = "${local.name}-api"
  location            = var.region
  ingress             = local.has_domain ? "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER" : "INGRESS_TRAFFIC_ALL"
  deletion_protection = local.is_demo
  template {
    service_account = google_service_account.runtime.email
    vpc_access {
      network_interfaces {
        network    = google_compute_network.vpc.name
        subnetwork = google_compute_subnetwork.run.name
      }
      # Memorystore goes over the VPC; a vendor's API keeps Cloud Run's own egress.
      egress = "PRIVATE_RANGES_ONLY"
    }
    volumes {
      name = "cloudsql"
      cloud_sql_instance { instances = [google_sql_database_instance.db.connection_name] }
    }
    containers {
      image   = local.api_image
      command = ["uvicorn", "core.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
      ports { container_port = 8000 }
      resources { limits = { cpu = "1", memory = "2Gi" } }
      dynamic "env" {
        for_each = local.backend_env
        content {
          name  = env.key
          value = env.value
        }
      }
      dynamic "env" {
        for_each = local.secret_env
        content {
          name = env.key
          value_source {
            secret_key_ref {
              secret  = env.value
              version = "latest"
            }
          }
        }
      }
      volume_mounts {
        name       = "cloudsql"
        mount_path = "/cloudsql"
      }
    }
  }
  depends_on = [google_secret_manager_secret_iam_member.runtime_reads, google_secret_manager_secret_version.database_url]
}

# The saq worker (ADR 0004 §4): no HTTP port, so it is a worker pool, not a service.
# MANUAL scaling at one instance keeps saq's sweeper, the 5-minute `recover` cron and
# the heartbeats running; a worker pool's CPU is always allocated, which is what a
# background queue needs. The memory covers a sync's scratch clone and its indexers
# (ADR 0018, README), which on Cloud Run come out of the container's memory.
resource "google_cloud_run_v2_worker_pool" "worker" {
  name                = "${local.name}-worker"
  location            = var.region
  deletion_protection = local.is_demo
  scaling {
    scaling_mode          = "MANUAL"
    manual_instance_count = var.worker_instances
  }
  template {
    service_account = google_service_account.runtime.email
    vpc_access {
      network_interfaces {
        network    = google_compute_network.vpc.name
        subnetwork = google_compute_subnetwork.run.name
      }
      # Everything through the VPC: the sandbox only takes traffic that arrives that
      # way, and GitHub, Jira and Anaplan leave through Cloud NAT's reserved address.
      egress = "ALL_TRAFFIC"
    }
    volumes {
      name = "cloudsql"
      cloud_sql_instance { instances = [google_sql_database_instance.db.connection_name] }
    }
    containers {
      image   = local.api_image
      command = ["python", "-m", "core.worker"]
      resources { limits = { cpu = "2", memory = "4Gi" } }
      dynamic "env" {
        for_each = merge(local.backend_env, { IQ_SANDBOX_URL = google_cloud_run_v2_service.sandbox.uri })
        content {
          name  = env.key
          value = env.value
        }
      }
      dynamic "env" {
        for_each = local.secret_env
        content {
          name = env.key
          value_source {
            secret_key_ref {
              secret  = env.value
              version = "latest"
            }
          }
        }
      }
      volume_mounts {
        name       = "cloudsql"
        mount_path = "/cloudsql"
      }
    }
  }
  depends_on = [google_secret_manager_secret_iam_member.runtime_reads, google_secret_manager_secret_version.database_url]
}

# The schema (ADR 0002 §1). Nothing migrates at boot, so an apply alone leaves Cloud SQL
# empty and the api fails on its first query: run this once after every deploy that ships
# a migration, `gcloud run jobs execute iq-<env>-migrate --region <region> --wait`. It is
# the api image with alembic's entry point, which the image already carries with
# alembic.ini; one attempt, since a failed migration is to be read, not retried blindly.
resource "google_cloud_run_v2_job" "migrate" {
  name                = "${local.name}-migrate"
  location            = var.region
  deletion_protection = local.is_demo
  template {
    template {
      service_account = google_service_account.runtime.email
      max_retries     = 0
      volumes {
        name = "cloudsql"
        cloud_sql_instance { instances = [google_sql_database_instance.db.connection_name] }
      }
      containers {
        image   = local.api_image
        command = ["alembic", "upgrade", "head"]
        env {
          name = "DATABASE_URL"
          value_source {
            secret_key_ref {
              secret  = google_secret_manager_secret.database_url.secret_id
              version = "latest"
            }
          }
        }
        volume_mounts {
          name       = "cloudsql"
          mount_path = "/cloudsql"
        }
      }
    }
  }
  depends_on = [google_secret_manager_secret_iam_member.runtime_reads, google_secret_manager_secret_version.database_url]
}

# PROTOLAB's code runner (ADR 0012 §2): internal ingress, so only traffic that came
# through the VPC reaches it, and a subnet with no NAT, so it reaches nothing itself.
# Its own identity holds no role, it mounts no secret and it opens no database.
resource "google_cloud_run_v2_service" "sandbox" {
  name                = "${local.name}-sandbox"
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_INTERNAL_ONLY"
  deletion_protection = local.is_demo
  template {
    service_account = google_service_account.sandbox.email
    scaling { max_instance_count = var.sandbox_max_instances }
    # One run per instance, as compose gives it one container to itself: a run that
    # misbehaves shares nothing with another run, and 1 CPU is a whole run's.
    max_instance_request_concurrency = 1
    vpc_access {
      network_interfaces {
        network    = google_compute_network.vpc.name
        subnetwork = google_compute_subnetwork.sandbox.name
      }
      egress = "ALL_TRAFFIC" # every packet into a subnet with no route out
    }
    containers {
      image = local.sandbox_image
      ports { container_port = 8080 } # sandbox/server.py listens there
      resources { limits = { cpu = "1", memory = "512Mi" } }
    }
  }
}

# `core.sandbox` sends no token (it holds no credential by design), so the network is
# the whole boundary: internal ingress above, and this grant lets the worker's call
# through once it has arrived over the VPC. If the org policy refuses `allUsers`
# (domain-restricted sharing), the alternative is an ID token from the worker, which
# is a core/sandbox change, not a Terraform one.
resource "google_cloud_run_v2_service_iam_member" "sandbox_invoker" {
  count    = var.public_iam ? 1 : 0
  name     = google_cloud_run_v2_service.sandbox.name
  location = var.region
  role     = "roles/run.invoker"
  member   = "allUsers"
}

# The browser calls the API directly (same origin, via the load balancer), so it's public; the app's auth (06 §5) is the boundary.
resource "google_cloud_run_v2_service_iam_member" "api_public" {
  count    = var.public_iam ? 1 : 0
  name     = google_cloud_run_v2_service.api.name
  location = var.region
  role     = "roles/run.invoker"
  member   = "allUsers"
}

# ---------------------------------------------------------------- web: the static export on Cloud Storage behind Cloud CDN (PRD 06 §4)
resource "google_storage_bucket" "web" {
  name                        = "${var.project_id}-web"
  location                    = var.region
  uniform_bucket_level_access = true
  force_destroy               = !local.is_demo
  website {
    main_page_suffix = "index.html" # /requests/ -> requests/index.html
    not_found_page   = "404.html"
  }
  depends_on = [google_project_service.apis]
}

# The site's files are public by definition; data only ever comes from the API.
resource "google_storage_bucket_iam_member" "web_public" {
  count  = var.public_iam ? 1 : 0
  bucket = google_storage_bucket.web.name
  role   = "roles/storage.objectViewer"
  member = "allUsers"
}

resource "google_compute_backend_bucket" "web" {
  count       = local.lb_count
  name        = "${local.name}-web"
  bucket_name = google_storage_bucket.web.name
  enable_cdn  = true
  cdn_policy {
    cache_mode  = "CACHE_ALL_STATIC" # HTML is published with Cache-Control: no-cache (make publish-web)
    default_ttl = 3600
  }
  custom_response_headers = [
    "Strict-Transport-Security: max-age=31536000; includeSubDomains",
    "X-Content-Type-Options: nosniff",
    "X-Frame-Options: DENY",
    "Referrer-Policy: strict-origin-when-cross-origin",
  ]
}

resource "google_compute_region_network_endpoint_group" "api" {
  count                 = local.lb_count
  name                  = "${local.name}-api"
  region                = var.region
  network_endpoint_type = "SERVERLESS"
  cloud_run {
    service = google_cloud_run_v2_service.api.name
  }
}

resource "google_compute_backend_service" "api" {
  count                 = local.lb_count
  name                  = "${local.name}-api"
  load_balancing_scheme = "EXTERNAL_MANAGED"
  backend {
    group = google_compute_region_network_endpoint_group.api[0].id
  }
}

resource "google_compute_global_address" "web" {
  count      = local.lb_count
  name       = "${local.name}-web"
  depends_on = [google_project_service.apis]
}

# One origin: /api/* goes to Cloud Run, everything else to the bucket, so vendor-auth cookies flow without CORS.
resource "google_compute_url_map" "web" {
  count           = local.lb_count
  name            = "${local.name}-web"
  default_service = google_compute_backend_bucket.web[0].id
  host_rule {
    hosts        = ["*"]
    path_matcher = "site"
  }
  path_matcher {
    name            = "site"
    default_service = google_compute_backend_bucket.web[0].id
    path_rule {
      paths   = ["/api", "/api/*"]
      service = google_compute_backend_service.api[0].id
    }
  }
}

resource "google_compute_managed_ssl_certificate" "web" {
  count = local.lb_count
  name  = "${local.name}-web"
  managed {
    domains = [var.domain]
  }
}

resource "google_compute_target_https_proxy" "web" {
  count            = local.lb_count
  name             = "${local.name}-web"
  url_map          = google_compute_url_map.web[0].id
  ssl_certificates = [google_compute_managed_ssl_certificate.web[0].id]
}

resource "google_compute_global_forwarding_rule" "https" {
  count                 = local.lb_count
  name                  = "${local.name}-https"
  load_balancing_scheme = "EXTERNAL_MANAGED"
  ip_address            = google_compute_global_address.web[0].id
  port_range            = "443"
  target                = google_compute_target_https_proxy.web[0].id
}

resource "google_compute_url_map" "http_redirect" {
  count = local.lb_count
  name  = "${local.name}-http-redirect"
  default_url_redirect {
    https_redirect = true
    strip_query    = false
  }
}

resource "google_compute_target_http_proxy" "http_redirect" {
  count   = local.lb_count
  name    = "${local.name}-http-redirect"
  url_map = google_compute_url_map.http_redirect[0].id
}

resource "google_compute_global_forwarding_rule" "http" {
  count                 = local.lb_count
  name                  = "${local.name}-http"
  load_balancing_scheme = "EXTERNAL_MANAGED"
  ip_address            = google_compute_global_address.web[0].id
  port_range            = "80"
  target                = google_compute_target_http_proxy.http_redirect[0].id
}

# ---------------------------------------------------------------- GitHub Actions: Workload Identity Federation (no keys)
resource "google_iam_workload_identity_pool" "github" {
  workload_identity_pool_id = "${local.name}-github"
  display_name              = "GitHub Actions"
  depends_on                = [google_project_service.apis]
}

resource "google_iam_workload_identity_pool_provider" "github" {
  workload_identity_pool_id          = google_iam_workload_identity_pool.github.workload_identity_pool_id
  workload_identity_pool_provider_id = "github"
  attribute_mapping = {
    "google.subject"       = "assertion.sub"
    "attribute.repository" = "assertion.repository"
  }
  attribute_condition = "assertion.repository == \"${var.github_repo}\""
  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }
}

resource "google_service_account" "ci" {
  account_id   = "${local.name}-ci"
  display_name = "INCEPTIQ ${var.environment} CI (deploys, evals)"
}

resource "google_service_account_iam_member" "ci_wif" {
  service_account_id = google_service_account.ci.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github.name}/attribute.repository/${var.github_repo}"
}

resource "google_project_iam_member" "ci" {
  for_each = toset(["roles/run.developer", "roles/artifactregistry.writer", "roles/aiplatform.user"])
  project  = var.project_id
  role     = each.value
  member   = "serviceAccount:${google_service_account.ci.email}"
}

# Deploy revisions that run as the runtime identity, and nothing else.
resource "google_service_account_iam_member" "ci_deploys_as_runtime" {
  service_account_id = google_service_account.runtime.name
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${google_service_account.ci.email}"
}

resource "google_storage_bucket_iam_member" "ci_publishes_web" {
  bucket = google_storage_bucket.web.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.ci.email}"
}
