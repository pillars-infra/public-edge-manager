use super::*;
use std::{collections::BTreeSet, net::IpAddr};

fn matches(expected: &Value, observed: &BTreeSet<IpAddr>) -> Result<bool> {
    let bad = || error(StatusCode::SERVICE_UNAVAILABLE, "invalid_dns_profile");
    let wanted = expected
        .as_array()
        .filter(|a| !a.is_empty())
        .ok_or_else(bad)?
        .iter()
        .map(|v| {
            v.as_str()
                .ok_or_else(bad)?
                .parse::<IpAddr>()
                .map_err(|_| bad())
        })
        .collect::<Result<BTreeSet<_>>>()?;
    Ok(wanted == *observed)
}

pub async fn verify(
    State(a): State<App>,
    h: HeaderMap,
    Path(name): Path<String>,
) -> Result<Json<Value>> {
    principal(&a, &h, false)?;
    let name = domain(&name).map_err(|_| error(StatusCode::BAD_REQUEST, "invalid_domain"))?;
    let cm = a.read().await?;
    let runtime_before = runtime(&cm)?;
    if !runtime_before["services"][&name].is_object() {
        return Err(error(StatusCode::NOT_FOUND, "service_not_registered"));
    }
    let profiles: Value = std::env::var("PUBLICEDGE_DNS_CHECKS")
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .ok_or(error(
            StatusCode::SERVICE_UNAVAILABLE,
            "dns_checks_not_configured",
        ))?;
    let p = &profiles[&name];
    if p["runtimeDigest"] != digest(&runtime_before) || p["uid"] != target(&cm)?["uid"] {
        return Err(error(StatusCode::CONFLICT, "stale_dns_profile"));
    }
    let observed = resolve(&name).await?;
    let matched = matches(&p["addresses"], &observed)?;
    if target(&a.read().await?)? != target(&cm)? {
        return Err(error(StatusCode::CONFLICT, "runtime_changed"));
    }
    Ok(Json(
        json!({"domain":name,"runtimeDigest":p["runtimeDigest"],"checkedAt":now(),"resolver":"system","addressSetMatches":matched,"answerCount":observed.len(),"authoritative":"not_checked"}),
    ))
}

#[test]
fn dns_set_equality() {
    let values = ["192.0.2.1", "2001:db8::1"]
        .into_iter()
        .map(|s| s.parse().unwrap())
        .collect();
    assert!(matches(&json!(["2001:db8::1", "192.0.2.1"]), &values).unwrap());
    assert!(!matches(&json!(["192.0.2.1"]), &values).unwrap());
    assert!(matches(&json!([]), &BTreeSet::new()).is_err());
}

async fn resolve(fqdn: &str) -> Result<BTreeSet<IpAddr>> {
    let observed = tokio::time::timeout(
        std::time::Duration::from_secs(5),
        tokio::net::lookup_host((fqdn, 0)),
    )
    .await
    .ok()
    .and_then(|r| r.ok())
    .ok_or(error(StatusCode::BAD_GATEWAY, "resolution_failed"))?
    .map(|a| a.ip())
    .collect::<BTreeSet<_>>();

    Ok(observed)
}
#[tokio::test]
async fn local_lookup() {
    let fqdn = domain("LOCALHOST.").unwrap();
    let addresses = resolve(&fqdn).await.unwrap();
    assert!(!addresses.is_empty() && addresses.iter().all(IpAddr::is_loopback));
}
