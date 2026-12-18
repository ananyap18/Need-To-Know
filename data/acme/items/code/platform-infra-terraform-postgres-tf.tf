# platform-infra: postgres resources. Maintainer: Gabriel Souza.
resource "acme_postgres" "main" {
  region   = "eu-west-2"
  replicas = 3
  tags     = { team = "platform" }
}
