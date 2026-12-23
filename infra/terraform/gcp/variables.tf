variable "environment" {
  description = "dev or demo: each has its own project and state (PRD 06 §6)."
  type        = string
  validation {
    condition     = contains(["dev", "demo"], var.environment)
    error_message = "environment must be dev or demo."
  }
}

variable "project_id" {
  description = "iq-dev or iq-demo."
  type        = string
}

variable "region" {
  type    = string
  default = "us-central1"
}

variable "domain" {
  description = "The site's hostname (e.g. inceptiq-dev.<your-domain>). Google-managed HTTPS needs a domain you control. Null deploys the backend alone: no load balancer, no certificate, no same-origin site, and the api answers on its own Cloud Run address."
  type        = string
  default     = null
}

variable "github_repo" {
  description = "Your owner/repo, allowed to impersonate the CI service account through Workload Identity Federation. Until it names a real repo, the pool matches nothing."
  type        = string
  default     = "your-org/inceptiq"
}

variable "image_tag" {
  type    = string
  default = "latest"
}

variable "db_tier" {
  type    = string
  default = "db-g1-small"
}

variable "redis_memory_gb" {
  description = "Memorystore for the saq queue (ADR 0004 §4). The queue holds jobs, not data."
  type        = number
  default     = 1
}

variable "sandbox_max_instances" {
  description = "How many PROTOLAB code runners may run at once (ADR 0012 §2)."
  type        = number
  default     = 4
}

variable "worker_instances" {
  description = "Worker pool instances, MANUAL scaling (ADR 0004 §4): one is enough to start, and saq's recover cron runs on one worker only."
  type        = number
  default     = 1
}

variable "index_runner" {
  description = "IQ_INDEX_RUNNER (ADR 0018 P.4). `local` indexes in the worker's own scratch; `job` is phase 3 and is refused at boot, so it is not offered here."
  type        = string
  default     = "local"
  validation {
    condition     = var.index_runner == "local"
    error_message = "index_runner must be local: phase 3's job runner is refused at boot."
  }
}

# ---------------------------------------------------------------- the public front door
variable "public_iam" {
  description = <<-EOT
    Grant the three `allUsers` bindings the Cloud Run architecture needs: invoker on the api
    and the sandbox, and objectViewer on the site bucket. Off by default, because an
    organization with domain-restricted sharing on
    (`constraints/iam.allowedPolicyMemberDomains`) refuses every one of them and the apply
    stops. With it off the Cloud Run services deploy and stay private. Turn it on only where the constraint is not enforced, or where the project
    holds an exception.
  EOT
  type        = bool
  default     = false
}
