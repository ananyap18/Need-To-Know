# platform-infra: network resources. Maintainer: Gabriel Souza.
resource "acme_network" "main" {
  region   = "eu-west-2"
  replicas = 3
  tags     = { team = "platform" }
}
