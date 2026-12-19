// Run "go run ./cmd/keys init" once, or "go run ./cmd/keys sign ORBIT.exe".
package main

import (
	"crypto/ed25519"
	"crypto/rand"
	"encoding/base64"
	"fmt"
	"orbit.local/windows/internal/signature"
	"os"
	"strings"
)

func main() {
	b64 := base64.StdEncoding
	if len(os.Args) == 2 && os.Args[1] == "init" {
		pub, key, err := ed25519.GenerateKey(rand.Reader)
		if err != nil {
			panic(err)
		}
		f, err := os.OpenFile("release.key", os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
		if err != nil {
			panic(err)
		}
		if _, err = f.WriteString(b64.EncodeToString(key.Seed())); err != nil {
			panic(err)
		}
		if err = f.Close(); err != nil {
			panic(err)
		}
		fmt.Println("Save release.key privately. Public key:", b64.EncodeToString(pub))
		return
	}
	if len(os.Args) != 3 || os.Args[1] != "sign" {
		panic("expected init or sign FILE")
	}
	seed, err := b64.DecodeString(os.Getenv("ORBIT_SIGNING_SEED"))
	if err != nil || len(seed) != ed25519.SeedSize {
		panic("invalid ORBIT_SIGNING_SEED")
	}
	key := ed25519.NewKeyFromSeed(seed)
	if b64.EncodeToString(key.Public().(ed25519.PublicKey)) != os.Getenv("ORBIT_PUBLIC_KEY") {
		panic("key mismatch")
	}
	data, err := os.ReadFile(os.Args[2])
	if err != nil {
		panic(err)
	}
	version, err := os.ReadFile("VERSION")
	if err != nil {
		panic(err)
	}
	if err = os.WriteFile(os.Args[2]+".sig", []byte(b64.EncodeToString(ed25519.Sign(key, signature.Message(strings.TrimSpace(string(version)), data)))), 0644); err != nil {
		panic(err)
	}
}
