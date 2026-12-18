# platform-infra: network resources. Maintainer: Chen Wei.
resource "acme_network" "main" {
  region   = "eu-west-1"
  replicas = 3
  tags     = { team = "platform" }
}
