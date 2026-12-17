package com.conflux.chatservice.identity.exception;

public class IdentityServiceUnavailableException extends RuntimeException {

    public IdentityServiceUnavailableException() {
        super("Identity authorization is temporarily unavailable");
    }
}
