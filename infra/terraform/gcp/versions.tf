terraform {
  required_version = ">= 1.9"
  required_providers {
    google = { source = "hashicorp/google", version = "~> 8.10" }

    random = { source = "hashicorp/random", version = "~> 3.9" }
  }

  # State per environment: `make tf-plan ENV=dev` passes bucket=iq-<env>-tfstate (README).
  backend "gcs" {
    prefix = "inceptiq"
  }
}

provider "google" {
  project        = var.project_id
  region         = var.region
  default_labels = { app = "inceptiq", environment = var.environment, managed_by = "terraform" }
}
