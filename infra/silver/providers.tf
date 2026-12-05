terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.0, < 6.0"
    }
  }
}

provider "aws" {
  region = var.region

  # The owner's tag convention of 2026-12-03, shared by every VLC repository: keys are PascalCase
  # and case-sensitive, and no other cost or ownership keys exist.
  default_tags {
    tags = {
      Project     = "vlc-housing"
      Repository  = "LeopoldWalther/vlc-housing-oracle"
      Environment = "prod"
      ManagedBy   = "terraform"
      Component   = "silver"
    }
  }
}
