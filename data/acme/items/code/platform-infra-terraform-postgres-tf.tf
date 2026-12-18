# platform-infra: postgres resources. Maintainer: Chen Wei.
resource "acme_postgres" "main" {
  region   = "eu-west-1"
  replicas = 2
  tags     = { team = "platform" }
}
