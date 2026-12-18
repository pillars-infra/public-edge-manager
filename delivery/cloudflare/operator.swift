import Foundation
import CryptoKit
import Security

// Sign locally. Only the public key and request signatures leave the operator host.
let args = CommandLine.arguments
guard args.count == 3, ["init","sign"].contains(args[1]) else { exit(64) }
let item: [String:Any] = [
    kSecClass as String: kSecClassGenericPassword,
    kSecAttrService as String: "org.pillars-infra.publicedge.operator",
    kSecAttrAccount as String: args[2]
]
var query = item
query[kSecReturnData as String] = true
var result: CFTypeRef?
let status = SecItemCopyMatching(query as CFDictionary, &result)
let key: Curve25519.Signing.PrivateKey
if status == errSecSuccess, let bytes = result as? Data {
    key = try Curve25519.Signing.PrivateKey(rawRepresentation: bytes)
} else if status == errSecItemNotFound && args[1] == "init" {
    key = Curve25519.Signing.PrivateKey()
    var add = item
    add[kSecValueData as String] = key.rawRepresentation
    add[kSecAttrAccessible as String] = kSecAttrAccessibleWhenUnlockedThisDeviceOnly
    guard SecItemAdd(add as CFDictionary,nil) == errSecSuccess else { exit(73) }
} else { exit(77) }
if args[1] == "init" {
    print(key.publicKey.rawRepresentation.base64EncodedString())
} else {
    let data = FileHandle.standardInput.readDataToEndOfFile()
    guard data.starts(with:Data("publicedge-v1\n".utf8)) else { exit(65) }
    print(try key.signature(for:data).base64EncodedString())
}
