# Neral Local formula source (LOCAL-P0-B §5.5 / plan §8.7).
# The lifecycle harness renders version/url/sha256 into this template for
# the local test tap; the public tap PR (B-26) reuses the same shape and
# is PR-4-gated.
class NeralLocal < Formula
  desc "Neral Local CLI and localhost web app"
  homepage "https://github.com/skago/neral-local"
  version "0.1.0-poc-b"
  url "file://REPLACE_WITH_TARBALL"
  sha256 "REPLACE_WITH_SHA256"
  license "Apache-2.0"

  depends_on macos: ">= :sonoma"
  depends_on arch: :arm64

  def install
    libexec.install Dir["*"]
    bin.install_symlink libexec/"neral"
  end

  # Read-only: version + help only. No Vault init, no Core start, no
  # browser, no user-directory writes (plan §8.7).
  test do
    assert_match version.to_s, shell_output("#{bin}/neral --version")
    system "#{bin}/neral", "--help"
  end
end
