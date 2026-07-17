import React from 'react';

const Container = ({ children, ...props }) => <div {...props}>{children}</div>;
const FormControlContext = React.createContext(undefined);

export const ActionRow = Container;
export const Alert = Container;
export const Badge = Container;
export const Button = ({ children, ...props }) => <button type="button" {...props}>{children}</button>;
export const Card = Container;
Card.Header = Container;
Card.Section = Container;

export const Form = ({ children, ...props }) => <form {...props}>{children}</form>;
Form.Group = ({ children, controlId }) => (
  <FormControlContext.Provider value={controlId}>
    <div>{children}</div>
  </FormControlContext.Provider>
);
Form.Label = ({ children, ...props }) => {
  const controlId = React.useContext(FormControlContext);
  return <label htmlFor={controlId} {...props}>{children}</label>;
};
Form.Control = ({ isInvalid, ...props }) => {
  const controlId = React.useContext(FormControlContext);
  return <input id={controlId} aria-invalid={isInvalid || undefined} {...props} />;
};
Form.Control.Feedback = Container;
Form.Check = ({ label, ...props }) => (
  <label>
    <input id={React.useContext(FormControlContext)} type="checkbox" {...props} />
    {label}
  </label>
);

export const Spinner = ({ screenReaderText }) => <span>{screenReaderText}</span>;
export const Stack = Container;
