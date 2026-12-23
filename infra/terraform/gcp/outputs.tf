output "registry" {
  value = local.registry
}

output "site_url" {
  description = "The site and the API at /api/* with a domain; without one, the api's own Cloud Run address and no site."
  value       = local.public_url
}

output "site_ip" {
  description = "Point the domain's A record here; the managed certificate activates once DNS resolves. Null without a domain, since no load balancer is created."
  value       = one(google_compute_global_address.web[*].address)
}

output "web_bucket" {
  description = "make publish-web uploads web/out/ here."
  value       = google_storage_bucket.web.name
}

output "workload_identity_provider" {
  description = "For google-github-actions/auth (workload_identity_provider)."
  value       = google_iam_workload_identity_pool_provider.github.name
}

output "ci_service_account" {
  value = google_service_account.ci.email
}

output "manual_secrets" {
  description = "Add a version to each before the first full apply (README)."
  value       = [for s in google_secret_manager_secret.manual : s.secret_id]
}

output "nat_ip" {
  description = "The worker's egress address: what a business allow-lists on its database firewall (ADR 0013 §4)."
  value       = google_compute_address.nat.address
}

output "sandbox_url" {
  description = "IQ_SANDBOX_URL, wired into the worker; internal ingress, so it answers only over the VPC."
  value       = google_cloud_run_v2_service.sandbox.uri
}
