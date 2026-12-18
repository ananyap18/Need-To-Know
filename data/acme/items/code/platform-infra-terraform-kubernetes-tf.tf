# platform-infra: kubernetes resources. Maintainer: Gabriel Souza.
resource "acme_kubernetes" "main" {
  region   = "eu-west-1"
  replicas = 2
  tags     = { team = "platform" }
}
