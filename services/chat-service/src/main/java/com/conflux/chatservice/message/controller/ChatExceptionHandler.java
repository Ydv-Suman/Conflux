package com.conflux.chatservice.message.controller;

import com.conflux.chatservice.identity.exception.IdentityServiceUnavailableException;
import org.springframework.http.HttpStatus;
import org.springframework.http.ProblemDetail;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

@RestControllerAdvice
class ChatExceptionHandler {

    @ExceptionHandler(IdentityServiceUnavailableException.class)
    ProblemDetail handleIdentityUnavailable(IdentityServiceUnavailableException ex) {
        return ProblemDetail.forStatusAndDetail(
                HttpStatus.SERVICE_UNAVAILABLE, ex.getMessage());
    }
}
