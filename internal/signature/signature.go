package signature

import "crypto/sha256"

// Bind the release tag to the executable, including for offline verification.
func Message(version string, data []byte) []byte {
	hash := sha256.Sum256(data)
	return append([]byte("ORBIT Windows x64 v"+version+"\n"), hash[:]...)
}
